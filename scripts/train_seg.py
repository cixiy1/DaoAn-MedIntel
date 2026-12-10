#!/usr/bin/env python3
"""本机训练 YOLOv8-seg，导出 ONNX 给树莓派推理。

流程：查数据集 → 训练 → 验证出指标 → 导出 ONNX + 类名表 → 打印该复制哪些文件到 Pi。

用法：
    python3 scripts/train_seg.py --check                     # 只体检数据集，不训练
    python3 scripts/train_seg.py                             # 按默认参数训练
    python3 scripts/train_seg.py --model yolov8s-seg.pt --epochs 80 --batch 8
    python3 scripts/train_seg.py --export-only runs/segment/rice/weights/best.pt

数据集目录（YOLO 分割标准格式）：
    datasets/rice_seg/
        data.yaml
        train/images/*.jpg   train/labels/*.txt
        val/images/*.jpg     val/labels/*.txt
标签每行：class_id x1 y1 x2 y2 ... （归一化多边形，至少 3 个点）
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA = os.path.join(BASE, "datasets", "rice_seg", "data.yaml")
MODEL_DIR = os.path.join(BASE, "backend", "models")
ONNX_OUT = os.path.join(MODEL_DIR, "rice_seg.onnx")


# 打印一行提示，统一前缀，方便从长日志里 grep
def info(msg: str) -> None:
    print(f"[train] {msg}", flush=True)


# 训练期间压住系统睡眠。macOS 的 idle sleep 看的是「用户有没有输入」，不看 CPU 占用,
# 屏幕一黑系统就按电源设置睡，训练进程被挂起。caffeinate 只挡空闲/磁盘/系统睡眠，
# 不挡熄屏，所以该黑的屏照黑。合盖睡眠它挡不住，那个要 pmset disablesleep。
# -w 绑自己的 pid：脚本被 kill -9 时 caffeinate 不会变成孤儿一直压着电源管理。
@contextlib.contextmanager
def keep_awake():
    proc = None
    if sys.platform == "darwin":
        try:
            proc = subprocess.Popen(
                ["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            info("防睡眠已开启：熄屏不影响训练（合盖仍会睡，别合盖）")
        except OSError as exc:
            info(f"caffeinate 起不来（{exc}），系统会按电源设置睡眠")
    try:
        yield
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()


# 检查 ultralytics 与 torch，缺了直接给出安装命令，别让人对着 ImportError 猜
def require_deps() -> None:
    try:
        import torch
        import ultralytics  # noqa: F401
    except ImportError as exc:
        info(f"缺少训练依赖：{exc}")
        info("安装：python3 -m pip install -r requirements-train.txt")
        raise SystemExit(2)
    info(f"torch {torch.__version__}，MPS 可用：{torch.backends.mps.is_available()}")
    info(f"ultralytics {ultralytics.__version__}")


# 读 data.yaml 并核对目录与标签，返回类别名列表
def check_dataset(data_yaml: str) -> list[str]:
    import yaml

    if not os.path.isfile(data_yaml):
        info(f"找不到 {data_yaml}")
        info("按 datasets/rice_seg/README.md 的目录约定准备数据，或改 --data 指向你的 data.yaml")
        raise SystemExit(2)

    with open(data_yaml, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    root = cfg.get("path") or os.path.dirname(data_yaml)
    if not os.path.isabs(root):
        root = os.path.normpath(os.path.join(os.path.dirname(data_yaml), root))

    names = cfg.get("names") or []
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names)]
    info(f"类别 {len(names)} 个：{names}")

    total = 0
    for split in ("train", "val"):
        rel = cfg.get(split) or f"{split}/images"
        img_dir = os.path.join(root, rel)
        lbl_dir = os.path.join(root, rel.replace("images", "labels"))
        imgs = [f for f in os.listdir(img_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))] if os.path.isdir(img_dir) else []
        lbls = [f for f in os.listdir(lbl_dir) if f.endswith(".txt")] if os.path.isdir(lbl_dir) else []
        info(f"{split}: {len(imgs)} 张图，{len(lbls)} 个标签文件")
        if not imgs:
            info(f"{split} 没图片，路径检查一下：{img_dir}")
            raise SystemExit(2)
        if len(lbls) < len(imgs) * 0.95:
            info(f"警告：{split} 标签数明显少于图片数，缺标签的图会被当负样本")
        total += len(imgs)
    info(f"合计 {total} 张")

    # 抽 3 个标签看格式：必须是 5 列以上、全是 0–1 的数
    lbl_dir = os.path.join(root, (cfg.get("train") or "train/images").replace("images", "labels"))
    sample = [f for f in os.listdir(lbl_dir) if f.endswith(".txt")][:3] if os.path.isdir(lbl_dir) else []
    for name in sample:
        with open(os.path.join(lbl_dir, name), encoding="utf-8") as f:
            line = (f.readline() or "").split()
        if not line:
            continue
        vals = [float(v) for v in line]
        ok = len(vals) >= 7 and len(vals) % 2 == 1 and all(0 <= v <= 1 for v in vals[1:])
        info(f"标签样例 {name}: {len(vals)} 个数，{'格式正常' if ok else '格式可疑（应为 class + 成对归一化坐标）'}")
    return names


# 训练。device 默认给 mps，跑不动再退回 cpu
def train(args, names: list[str]) -> str:
    from ultralytics import YOLO

    device = args.device
    if device == "auto":
        import torch

        device = "mps" if torch.backends.mps.is_available() else "cpu"

    info(f"开始训练：{args.model}，{args.epochs} epochs，imgsz={args.imgsz}，batch={args.batch}，device={device}")
    started = time.time()
    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        project=os.path.join(BASE, "runs", "segment"),
        name=args.name,
        exist_ok=True,
        patience=args.patience,
        workers=args.workers,
        cache=args.cache or False,
        # 分割任务常用的增强：小目标多、光照差异大，翻转与 HSV 必须有
        fliplr=0.5,
        flipud=0.0,
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.4,
        mosaic=1.0,
        close_mosaic=10,
        plots=True,
        verbose=True,
    )
    cost = time.time() - started
    best = os.path.join(BASE, "runs", "segment", args.name, "weights", "best.pt")
    info(f"训练完成，用时 {cost / 60:.1f} 分钟，权重 {best}")

    # 验证集指标：分割看 mask 的 mAP，框的 mAP 只作参考
    metrics = model.val(data=args.data, imgsz=args.imgsz, device=device, split="val")
    info(f"mask mAP50={metrics.seg.map50:.4f}  mAP50-95={metrics.seg.map:.4f}")
    info(f"box  mAP50={metrics.box.map50:.4f}  mAP50-95={metrics.box.map:.4f}")
    for i, name in enumerate(names):
        try:
            info(f"  {name}: P={metrics.seg.p[i]:.3f} R={metrics.seg.r[i]:.3f} mAP50={metrics.seg.ap50[i]:.3f}")
        except Exception:
            break
    return best


# 导出 ONNX 并写类名表；Pi 端 segmenter 会读同名 .json
def export(weights: str, names: list[str], imgsz: int) -> None:
    from ultralytics import YOLO

    os.makedirs(MODEL_DIR, exist_ok=True)
    info(f"导出 ONNX：{weights} → {ONNX_OUT}")
    model = YOLO(weights)
    path = model.export(format="onnx", imgsz=imgsz, opset=12, simplify=True, dynamic=False)
    shutil.copy(path, ONNX_OUT)

    names_json = os.path.splitext(ONNX_OUT)[0] + ".json"
    with open(names_json, "w", encoding="utf-8") as f:
        json.dump({i: n for i, n in enumerate(names)}, f, ensure_ascii=False, indent=2)

    size_mb = os.path.getsize(ONNX_OUT) / 1048576
    info(f"ONNX {size_mb:.1f} MB，类名表 {os.path.basename(names_json)}")
    info("复制到树莓派：")
    info(f"  scp {ONNX_OUT} {names_json} <user>@<pi>:{BASE}/backend/models/")


# 命令行入口
def main() -> int:
    ap = argparse.ArgumentParser(description="训练 YOLOv8-seg 并导出 ONNX")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--model", default="yolov8n-seg.pt", help="n/s/m/l，越大越慢越准")
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default="auto", help="auto / mps / cpu")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--patience", type=int, default=20)
    ap.add_argument("--cache", default="", help="ram / disk，留空不缓存。mac 上 dataloader 常被压成 0 个 worker，缓存能省掉重复解码")
    ap.add_argument("--name", default="rice")
    ap.add_argument("--check", action="store_true", help="只体检数据集")
    ap.add_argument("--export-only", default="", help="跳过训练，直接导出指定权重")
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()

    require_deps()

    if args.export_only:
        names = check_dataset(args.data)
        export(args.export_only, names, args.imgsz)
        return 0

    names = check_dataset(args.data)
    if args.check:
        info("数据集检查通过（未训练）")
        return 0

    with keep_awake():
        best = train(args, names)
    if not args.no_export:
        export(best, names, args.imgsz)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

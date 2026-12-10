#!/usr/bin/env python3
"""从 Roboflow Universe 拉一个公开分割数据集，整理成本项目的 YOLO 目录结构。

用法：
    # key 也可以放环境变量 ROBOFLOW_API_KEY
    python3 scripts/fetch_dataset.py --key <API_KEY>
    python3 scripts/fetch_dataset.py --key <API_KEY> --project rice-seg --version 3
    python3 scripts/fetch_dataset.py --key <API_KEY> --dry-run     # 只打印会下什么

做的事：
    1. 调 Roboflow SDK 下载 yolov8 格式到 datasets/_download/<owner>-<project>-<ver>/
    2. 读它的 data.yaml，拿到类别名
    3. 按类名映射到本项目的类别；没映射上的类整条丢弃（带统计）
    4. 复制图片和标签到 datasets/rice_seg/{train,val,test}/，重写 data.yaml
    5. 打印每类的图片数与实例数

Roboflow 的 key 在账号设置里：Roboflow → Settings → API Keys → Private API Key。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DEST = os.path.join(BASE, "datasets", "rice_seg")
RAW_DIR = os.path.join(BASE, "datasets", "_download")

# 默认用 3220 张那份（v8，640×640）：四类都有几百个实例，够训一版能用的
DEFAULT_WORKSPACE = "yolov8begin-73xy0"
DEFAULT_PROJECT = "rice-seg"
DEFAULT_VERSION = 8

# Roboflow 上的类名 → 本项目类名。大小写和下划线都不敏感，
# 对不上的类会被丢弃；要保留就加在这里，同时把 data.yaml 的 names 一起改。
CLASS_ALIASES = {
    "blast": "稻瘟病",
    "rice_blast": "稻瘟病",
    "riceblast": "稻瘟病",
    "brownspot": "胡麻斑病",
    "brown_spot": "胡麻斑病",
    "bacterialblight": "白叶枯病",
    "bacterial_leaf_blight": "白叶枯病",
    "bacterialleafblight": "白叶枯病",
    "sheath_blight": "纹枯病",
    "sheathblight": "纹枯病",
    "tungro": "东格鲁病",
    "healthy": "健康叶片",
}

# 项目最终的类别与顺序，必须和 data.yaml 的 names 一致。
# 这份数据集没有纹枯病，勉强留着会得到一个空类，所以换成它有的四类。
FINAL_CLASSES = ["稻瘟病", "白叶枯病", "胡麻斑病", "东格鲁病"]


# 统一前缀打印，方便从长日志里 grep
def info(msg: str) -> None:
    print(f"[fetch] {msg}", flush=True)


# 把 Roboflow 的类名归一化后查映射表
def normalize(name: str) -> str:
    return name.strip().lower().replace("-", "_").replace(" ", "_")


# 下载一个版本到本地，返回解压后的目录
#
# 不用 SDK：`rf.workspace(slug)` 会先拉工作区项目列表，对别人的公开数据集
# 这一步会 404（没有该工作区的权限），但导出接口本身是通的。
def download(workspace: str, project: str, version: int, key: str) -> str:
    import urllib.request
    import zipfile

    out_dir = os.path.join(RAW_DIR, f"{project}-v{version}")
    if os.path.isdir(os.path.join(out_dir, "train", "images")):
        info(f"已存在，跳过下载：{out_dir}")
        return out_dir

    api = (
        f"https://api.roboflow.com/{workspace}/{project}/{version}/yolov8"
        f"?api_key={key}"
    )
    info(f"请求导出链接：{workspace}/{project} v{version}")
    with urllib.request.urlopen(api, timeout=120) as resp:
        meta = json.loads(resp.read())
    export = meta.get("export") or {}
    link = export.get("link")
    if not link:
        raise SystemExit(f"[fetch] 导出未就绪或无可下载链接：{meta.get('progress')}")
    info(f"待下载 {export.get('size', 0):.1f} MB")

    os.makedirs(RAW_DIR, exist_ok=True)
    zip_path = out_dir + ".zip"
    info("开始下载……")
    urllib.request.urlretrieve(link, zip_path)
    info(f"下载完成：{os.path.getsize(zip_path) / 1e6:.1f} MB")

    os.makedirs(out_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(out_dir)
    os.remove(zip_path)
    info(f"已解压到 {out_dir}")
    return out_dir


# 读 Roboflow 生成的 data.yaml，取出 names
def read_names(raw: str) -> list[str]:
    import yaml

    path = os.path.join(raw, "data.yaml")
    if not os.path.exists(path):
        raise SystemExit(f"[fetch] 下载目录里没有 data.yaml：{raw}")
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    names = cfg.get("names") or []
    if isinstance(names, dict):
        return [names[k] for k in sorted(names)]
    return list(names)


# 按映射表把源类别压到 FINAL_CLASSES，返回 {源 id: 目标 id}，对不上的值为 None
def build_mapping(names: list[str]) -> dict[int, int | None]:
    mapping: dict[int, int | None] = {}
    for i, name in enumerate(names):
        cn = CLASS_ALIASES.get(normalize(name))
        mapping[i] = FINAL_CLASSES.index(cn) if cn in FINAL_CLASSES else None
    return mapping


# 复制一个 split 的图片与标签，顺带重写标签里的 class_id
def copy_split(
    raw: str,
    dest: str,
    split: str,
    out_split: str,
    mapping: dict[int, int | None],
) -> tuple[int, int, dict[int, int]]:
    img_dir = os.path.join(raw, split, "images")
    lbl_dir = os.path.join(raw, split, "labels")
    if not os.path.isdir(img_dir):
        return 0, 0, {}

    out_img = os.path.join(dest, out_split, "images")
    out_lbl = os.path.join(dest, out_split, "labels")
    os.makedirs(out_img, exist_ok=True)
    os.makedirs(out_lbl, exist_ok=True)

    kept_imgs = 0
    kept_inst = 0
    per_class: dict[int, int] = {}

    for name in sorted(os.listdir(img_dir)):
        stem, ext = os.path.splitext(name)
        if ext.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        lbl_path = os.path.join(lbl_dir, stem + ".txt")

        rows = []
        if os.path.exists(lbl_path):
            with open(lbl_path, encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) < 5:
                        continue
                    src_cls = int(parts[0])
                    dst_cls = mapping.get(src_cls)
                    if dst_cls is None:
                        continue
                    rows.append(" ".join([str(dst_cls)] + box_to_poly(parts[1:])))
                    per_class[dst_cls] = per_class.get(dst_cls, 0) + 1
                    kept_inst += 1

        # 整张图一个目标都没有（全是不要的类）就不搬了，省得占位
        if not rows:
            continue

        shutil.copy2(os.path.join(img_dir, name), os.path.join(out_img, name))
        with open(os.path.join(out_lbl, stem + ".txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
        kept_imgs += 1

    return kept_imgs, kept_inst, per_class


# 把一行标注统一成多边形坐标串
#
# 这份数据集的标注是混的：一部分画了多边形（1+2k 个字段），
# 另一部分是检测框（cx cy w h）。分割训练不吃框，这里把框展开成
# 四角矩形，形状上等同于原来的框，不会漏掉那些实例。
def box_to_poly(vals: list[str]) -> list[str]:
    nums = [float(v) for v in vals]
    if len(nums) >= 6 and len(nums) % 2 == 0:
        # 已经是多边形，原样保留
        return [f"{v:.6f}" for v in nums]

    cx, cy, w, h = nums[:4]
    x1, x2 = max(0.0, cx - w / 2), min(1.0, cx + w / 2)
    y1, y2 = max(0.0, cy - h / 2), min(1.0, cy + h / 2)
    return [f"{v:.6f}" for v in (x1, y1, x2, y1, x2, y2, x1, y2)]


# 写本项目用的 data.yaml
def write_yaml(dest: str) -> None:
    # path 必须是绝对路径：ultralytics 按「当前工作目录」解析这里的相对路径，
    # 不是按 data.yaml 所在目录，写 "." 会去找 <项目根>/train/images
    lines = [
        "# YOLOv8-seg 数据集配置",
        "# 由 scripts/fetch_dataset.py 生成，类别顺序与标签一致，改顺序会让模型学错",
        "",
        f"path: {os.path.abspath(dest)}",
        "train: train/images",
        "val: val/images",
        "",
        "names:",
    ]
    for i, name in enumerate(FINAL_CLASSES):
        lines.append(f"  {i}: {name}")
    with open(os.path.join(dest, "data.yaml"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# 命令行入口
def main() -> int:
    ap = argparse.ArgumentParser(description="从 Roboflow 拉公开分割数据集并整理成本项目格式")
    ap.add_argument("--key", default=os.environ.get("ROBOFLOW_API_KEY", ""), help="Roboflow Private API Key")
    ap.add_argument("--workspace", default=DEFAULT_WORKSPACE)
    ap.add_argument("--project", default=DEFAULT_PROJECT)
    ap.add_argument("--version", type=int, default=DEFAULT_VERSION)
    ap.add_argument("--dest", default=DEFAULT_DEST)
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不下载")
    args = ap.parse_args()

    if args.dry_run:
        info(f"将下载 {args.workspace}/{args.project} v{args.version}（yolov8 格式）")
        info(f"整理到 {args.dest}")
        info(f"目标类别：{FINAL_CLASSES}")
        return 0

    if not args.key:
        # 不想把 key 贴在命令行（会进 shell history）就写到项目根的 .roboflow_key，
        # 该文件已在 .gitignore 里
        key_file = os.path.join(BASE, ".roboflow_key")
        if os.path.exists(key_file):
            with open(key_file, encoding="utf-8") as f:
                args.key = f.read().strip()
            if args.key:
                info(f"从 {os.path.basename(key_file)} 读到 key")

    if not args.key:
        info("缺 API key：--key <KEY>、环境变量 ROBOFLOW_API_KEY，或写进 .roboflow_key")
        info("取法：Roboflow → Settings → API Keys → Private API Key")
        return 2

    raw = download(args.workspace, args.project, args.version, args.key)
    info(f"已下载到 {raw}")

    names = read_names(raw)
    info(f"源类别 {len(names)} 个：{names}")
    mapping = build_mapping(names)
    for src, dst in mapping.items():
        info(f"  {names[src]:28s} → {FINAL_CLASSES[dst] if dst is not None else '丢弃'}")

    total_img = total_inst = 0
    for split in ("train", "valid", "test"):
        out_split = "val" if split == "valid" else split
        imgs, inst, per = copy_split(raw, args.dest, split, out_split, mapping)
        total_img += imgs
        total_inst += inst
        detail = "，".join(f"{FINAL_CLASSES[k]} {v}" for k, v in sorted(per.items()))
        info(f"{out_split}: {imgs} 张图，{inst} 个实例" + (f"（{detail}）" if detail else ""))

    if total_img == 0:
        info("一张图都没留下 —— 类名对不上，先把源类别加到 CLASS_ALIASES")
        return 1

    write_yaml(args.dest)
    info(f"完成：{total_img} 张图、{total_inst} 个实例，配置写到 {os.path.join(args.dest, 'data.yaml')}")
    info("下一步：python3 scripts/train_seg.py --check")
    info("训练时注意 imgsz：Roboflow 若导出 224 或 416 的图，--imgsz 就跟着给 320 / 640")
    return 0


if __name__ == "__main__":
    sys.exit(main())

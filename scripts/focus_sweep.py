#!/usr/bin/env python3
"""焦平面扫描：判断这颗镜头到底在哪段距离能看清。

用途：镜头不能旋转调焦（定焦或被胶锁死）时，用它测出合焦距离，
     再把支架工作距离定在那个位置。

用法（在树莓派上）：
    .venv/bin/python scripts/focus_sweep.py
    .venv/bin/python scripts/focus_sweep.py --seconds 30 --camera 0
    .venv/bin/python scripts/focus_sweep.py --save-dir /tmp/sweep

操作：运行后拿一片有纹理的叶片（或一张印字的纸），
     从贴近镜头约 5cm 处开始，用整段时长匀速推到约 100cm，
     中途不要停太久，也不要改变照射角度。

输出：终端实时显示分数与进度条；结束时打印逐秒均值曲线，
     并把原始数据写到 --json（默认 /tmp/focus_sweep.json），
     同时把每秒的一张样张存到 --save-dir，便于回看。

判读：
    曲线有明显峰值        → 该时间点对应的距离就是合焦距离，把工作距离定在那里
    越推越高、末尾最高    → 焦平面在 1m 以外，继续往远处推再测一次
    越推越低、开头最高    → 焦平面比 5cm 还近，是微距模组
    全程平坦且 < 100      → 光学本身失焦（膜未撕 / 镜片与 sensor 的间距不对），
                            调焦无效，只能换镜头或换模组
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np


def _gray(arr: np.ndarray) -> np.ndarray:
    return arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587 + arr[:, :, 2] * 0.114


def _laplacian(gray: np.ndarray) -> np.ndarray:
    pad = np.pad(gray, 1, mode="edge")
    return pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:] - 4.0 * pad[1:-1, 1:-1]


def sharpness(arr: np.ndarray, block: int = 240) -> float:
    """最锐区块的拉普拉斯方差。只取最锐区块，避免大片平滑背景拉低均值。"""
    lap = _laplacian(_gray(arr.astype(np.float32)))
    h, w = lap.shape
    block = min(block, h, w)
    best = 0.0
    for y in range(0, max(1, h - block + 1), block):
        for x in range(0, max(1, w - block + 1), block):
            best = max(best, float(lap[y : y + block, x : x + block].var()))
    return best


def _bar(value: float, top: float = 600.0, width: int = 28) -> str:
    filled = int(min(1.0, value / top) * width)
    return "█" * filled + "·" * (width - filled)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="摄像头焦平面扫描")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--json", default="/tmp/focus_sweep.json")
    parser.add_argument("--save-dir", default="/tmp/focus_sweep")
    parser.add_argument("--no-save", action="store_true", help="不存样张")
    args = parser.parse_args(argv)

    try:
        from picamera2 import Picamera2
    except Exception as exc:
        print(f"无法导入 picamera2：{exc}\n先执行 sudo apt install python3-picamera2")
        return 2

    if not args.no_save:
        os.makedirs(args.save_dir, exist_ok=True)

    cam = Picamera2(camera_num=args.camera)
    cam.configure(
        cam.create_video_configuration(
            main={"size": (args.width, args.height), "format": "RGB888"},
            controls={"NoiseReductionMode": 0, "Sharpness": 1.0},
        )
    )
    cam.start()
    time.sleep(2.0)  # 等 AE/AWB 收敛

    samples: list[list[float]] = []  # [[t, score, mean], ...]
    saved_at: set[int] = set()
    best = 0.0
    best_t = 0.0
    started = time.time()

    print(f"扫描 {args.seconds:.0f} 秒：拿叶片从 ~5cm 匀速推到 ~100cm，保持照射角度不变\n", flush=True)

    while True:
        t = time.time() - started
        if t >= args.seconds:
            break
        arr = cam.capture_array()
        score = sharpness(arr)
        samples.append([round(t, 3), round(score, 2), round(float(arr.mean()), 2)])
        if score > best:
            best, best_t = score, t
        bar = _bar(score)
        print(f"\r{t:5.1f}s  {score:7.1f}  [{bar}]  最佳 {best:7.1f} @ {best_t:4.1f}s   ", end="", flush=True)

        sec = int(t)
        if not args.no_save and sec not in saved_at:
            saved_at.add(sec)
            try:
                from PIL import Image

                Image.fromarray(arr).save(os.path.join(args.save_dir, f"{sec:02d}s.jpg"), quality=88)
            except Exception:
                pass
        time.sleep(0.05)

    cam.stop()
    cam.close()

    # 逐秒均值
    per_sec: dict[int, list[float]] = {}
    for t, s, _ in samples:
        per_sec.setdefault(int(t), []).append(s)
    curve = [(k, round(sum(v) / len(v), 1)) for k, v in sorted(per_sec.items())]

    print("\n\n逐秒平均清晰度：")
    top = max((v for _, v in curve), default=1.0) or 1.0
    for sec, val in curve:
        print(f"  {sec:3d}s  {val:7.1f}  {_bar(val, top=top)}")

    peak_sec, peak_val = max(curve, key=lambda kv: kv[1]) if curve else (0, 0.0)
    first_val = curve[0][1] if curve else 0.0
    last_val = curve[-1][1] if curve else 0.0

    print(f"\n峰值 {peak_val:.1f} @ {peak_sec}s（全程最佳 {best:.1f} @ {best_t:.1f}s）")
    if peak_val < 100:
        verdict = "全程平坦且偏低：光学本身失焦，调焦无效（查保护膜 / 镜片与 sensor 间距 / 换镜头）"
    elif peak_sec == curve[-1][0] and last_val >= first_val * 1.5:
        verdict = "末尾最高：焦平面在 1m 以外，往更远处再扫一次"
    elif peak_sec == curve[0][0] and first_val >= last_val * 1.5:
        verdict = "开头最高：焦平面比 5cm 更近，是微距模组"
    else:
        verdict = f"存在峰值：合焦大约在峰值时间点对应的距离，按扫描速度换算后把工作距离定在那一档"
    print(f"判读：{verdict}")

    payload = {
        "camera": args.camera,
        "size": [args.width, args.height],
        "seconds": args.seconds,
        "samples": samples,
        "curve": curve,
        "peak": {"second": peak_sec, "score": peak_val},
        "verdict": verdict,
    }
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f"原始数据：{args.json}")
    if not args.no_save:
        print(f"每秒样张：{args.save_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

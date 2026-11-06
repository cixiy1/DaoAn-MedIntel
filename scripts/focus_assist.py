#!/usr/bin/env python3
"""现场调焦辅助：连续取图并实时显示清晰度，供手动旋转镜头对焦时参考。

用法（在树莓派上）：
    .venv/bin/python scripts/focus_assist.py
    .venv/bin/python scripts/focus_assist.py --camera 1        # 第二路
    .venv/bin/python scripts/focus_assist.py --seconds 30      # 定时结束
    .venv/bin/python scripts/focus_assist.py --save a.jpg      # 退出时保存最清晰帧

指标说明：
    取画面中最锐的 320x320 区块的拉普拉斯方差（而不是全图），
    因为对焦时重点区域清晰即可，全图平均会被大片平滑背景拉低。
    参考量级：严重失焦 <50，能认出细节 100~300，合焦 400+。

调法：缓慢小幅旋转镜头（或调焦环），让数字爬到最大且稳定，然后锁紧。
退出（Ctrl+C）时若已指定 --save，会把过程中最清晰的一帧存下来。
"""
from __future__ import annotations

import argparse
import sys
import time

import numpy as np
from PIL import Image


def _gray(arr: np.ndarray) -> np.ndarray:
    return arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587 + arr[:, :, 2] * 0.114


def _laplacian(gray: np.ndarray) -> np.ndarray:
    pad = np.pad(gray, 1, mode="edge")
    return pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:] - 4.0 * pad[1:-1, 1:-1]


def sharpness(arr: np.ndarray, block: int = 320) -> tuple[float, float]:
    """返回 (最锐区块方差, 全图方差)。"""
    lap = _laplacian(_gray(arr.astype(np.float32)))
    h, w = lap.shape
    best = 0.0
    for y in range(0, max(1, h - block + 1), block):
        for x in range(0, max(1, w - block + 1), block):
            best = max(best, float(lap[y : y + block, x : x + block].var()))
    return best, float(lap.var())


def _bar(value: float, top: float = 600.0, width: int = 32) -> str:
    filled = int(min(1.0, value / top) * width)
    return "█" * filled + "·" * (width - filled)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="树莓派摄像头调焦辅助")
    parser.add_argument("--camera", type=int, default=0, help="摄像头编号（双目用 0/1）")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--seconds", type=float, default=0, help="运行秒数，0 表示直到 Ctrl+C")
    parser.add_argument("--save", default="", help="退出时保存最清晰的一帧到该路径")
    args = parser.parse_args(argv)

    try:
        from picamera2 import Picamera2
    except Exception as exc:  # pragma: no cover - 无摄像头的机器上直接提示
        print(f"无法导入 picamera2：{exc}\n先执行 sudo apt install python3-picamera2")
        return 2

    cam = Picamera2(camera_num=args.camera)
    cam.configure(
        cam.create_video_configuration(main={"size": (args.width, args.height), "format": "RGB888"})
    )
    cam.start()
    time.sleep(1.5)  # 等 AE/AWB 收敛，否则前几帧不可信

    best_score = 0.0
    best_frame = None
    started = time.time()
    print("缓慢旋转镜头，让清晰度数字变大；Ctrl+C 结束\n")

    try:
        while True:
            arr = cam.capture_array()
            score, overall = sharpness(arr)
            if score > best_score:
                best_score = score
                best_frame = arr.copy()
                mark = " ← 新最佳"
            else:
                mark = ""
            filled = _bar(score)
            print(f"\r清晰度 {score:7.1f}  [{filled}]  全图 {overall:6.1f}  最佳 {best_score:7.1f}{mark}   ",
                  end="", flush=True)
            if args.seconds and time.time() - started >= args.seconds:
                break
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        cam.stop()
        cam.close()

    print(f"\n\n结束：最佳清晰度 {best_score:.1f}")
    if best_score < 50:
        print("判定：严重失焦。先确认镜头上没有保护膜，再检查镜头是否松动/未旋到位。")
    elif best_score < 150:
        print("判定：仍偏软。继续小幅调整，或检查是否用了广角镜头（边缘天然偏软）。")
    else:
        print("判定：可用。用 --save 存一张确认病斑纹理能看清。")

    if args.save and best_frame is not None:
        Image.fromarray(best_frame).save(args.save, quality=92)
        print(f"最清晰帧已保存：{args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

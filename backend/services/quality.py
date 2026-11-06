"""质量层：拍摄质量与域外内容检测。

拒识的第一道闸在 guard（格式 / 大小 / EXIF），第二道在这里（画面内容）。
作用是把「拍糊了」「过曝了」「根本不是稻叶」挡在模型之前——
CNN 对垃圾输入照样会给出高置信度，靠阈值兜不住。

全部用 numpy + PIL，不引 OpenCV（Pi 上省 40MB 依赖），单帧 < 10ms。
阈值都是经验值，需按真实田间样本标定（见 TODO 第六项）。
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageOps

# 低于此短边，病斑细节已经不够，直接判不合格
MIN_SHORT_SIDE = 320
# 分析前统一缩到这个长边，保证拉普拉斯方差在不同分辨率间可比
ANALYZE_LONG_SIDE = 640

# 以下四个阈值按 640px 分析尺度标定
BLUR_VAR = 55.0          # 拉普拉斯方差，低于此判模糊
DARK_MEAN = 38.0         # 灰度均值，低于此判过暗
BRIGHT_MEAN = 210.0      # 灰度均值，高于此判过曝
OVEREXPOSED_RATIO = 0.22  # 近饱和像素占比（>250），高于此判高光溢出
LEAF_RATIO = 0.06        # 叶片像素占比，低于此判「画面里没有叶子」


@dataclass
class QualityVerdict:
    ok: bool
    code: str = "ok"
    reason: str = ""
    metrics: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "code": self.code, "reason": self.reason, "metrics": self.metrics}


def _laplacian_var(gray: np.ndarray) -> float:
    """3x3 拉普拉斯算子的响应方差。

    用切片相加代替卷积，避免 scipy/opencv 依赖；640px 输入下开销可忽略。
    """
    pad = np.pad(gray, 1, mode="edge")
    out = (
        pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]
        - 4.0 * pad[1:-1, 1:-1]
    )
    return float(out.var())


class QualityCheck:
    """规则实现。以后要换成小 CNN（域外分类）时，保持 check() 签名即可。"""

    name = "rules"

    def __init__(
        self,
        blur_var: float = BLUR_VAR,
        leaf_ratio: float = LEAF_RATIO,
        dark_mean: float = DARK_MEAN,
        bright_mean: float = BRIGHT_MEAN,
    ) -> None:
        self.blur_var = blur_var
        self.leaf_ratio = leaf_ratio
        self.dark_mean = dark_mean
        self.bright_mean = bright_mean

    def check(self, data: bytes) -> QualityVerdict:
        try:
            img = Image.open(io.BytesIO(data))
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
        except Exception:
            return QualityVerdict(False, "decode", "图片无法解码，请换一张 JPG / PNG")

        w, h = img.size
        short = min(w, h)

        scale = ANALYZE_LONG_SIDE / max(w, h)
        if scale < 1.0:
            img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR)
        arr = np.asarray(img, dtype=np.float32)

        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        gray = 0.299 * r + 0.587 * g + 0.114 * b

        metrics = {
            "width": w,
            "height": h,
            "blurVariance": round(_laplacian_var(gray), 1),
            "brightness": round(float(gray.mean()), 1),
            "overexposedRatio": round(float((gray > 250).mean()), 3),
            # ExG（超绿指数）是农业遥感的常用植被指标，比单纯看绿色通道稳
            "leafRatio": round(float(((2 * g - r - b > 20) & (g > 40)).mean()), 3),
        }

        if short < MIN_SHORT_SIDE:
            return QualityVerdict(
                False, "too_small", f"分辨率过低（短边 {short}px），请至少 {MIN_SHORT_SIDE}px 后重拍", metrics
            )

        # 先判曝光：过曝画面本身就没有高频细节，会和「模糊」混淆，先报更准的原因
        if metrics["brightness"] < self.dark_mean:
            return QualityVerdict(False, "dark", "画面过暗，请补光或避开逆光后重拍", metrics)
        if metrics["brightness"] > self.bright_mean or metrics["overexposedRatio"] > OVEREXPOSED_RATIO:
            return QualityVerdict(False, "overexposed", "画面过曝，病斑细节已丢失，请避开强光或阴影拍摄", metrics)

        # 先判「有没有叶子」再判清晰度：纯色/白墙这类图两个条件都满足，
        # 但用户更需要知道「画面里没有病叶」，而不是「你拍糊了」
        if metrics["leafRatio"] < self.leaf_ratio:
            return QualityVerdict(
                False, "no_leaf", "画面中未检测到水稻叶片，请让病叶充满画面后重拍", metrics
            )

        if metrics["blurVariance"] < self.blur_var:
            return QualityVerdict(False, "blur", "画面模糊，请保持稳定、对准病斑后重拍", metrics)

        return QualityVerdict(True, "ok", "", metrics)

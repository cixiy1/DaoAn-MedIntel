"""视觉层：无深度模型权重时的可解释基线分类器。

为什么需要它：
    只有 ONNX 权重才谈得上准确率，但权重要训练、要标定。在那之前如果直接
    返回固定结果（"稻瘟病 0.91"），系统对任何输入都给同一个答案——这种实现
    在现场一旦被换图测试就会暴露，比没有实现更糟。

    这里给出的是真实的计算：把画面拆成"叶片"与"非叶片"、再把叶片拆成
    "健康组织 / 褐变 / 枯白 / 黄化"，用各类病斑占叶面积的比例和空间分布
    给四类打分。它不训练、不依赖权重、在树莓派上一帧几十毫秒，且每一步
    都能画出来给人看。

它不是什么：
    不是深度模型。对稻瘟病与胡麻叶斑、纹枯病与生理性黄化的区分能力有限，
    所以置信度被刻意压在上限 0.85，特征不足时主动落进灰区，交给云端 VLM
    复核或拒识。宁可疑、不可乱判。

判据来源：
    病斑颜色分区参考《水稻病虫害诊断图谱》对四类症状的描述——
      稻瘟病：梭形病斑，中心灰白、边缘褐色；
      白叶枯病：叶尖叶缘起，呈黄白色条斑，后变灰白；
      纹枯病：云纹状枯斑，多自叶鞘向上，黄褐相间；
      健康叶片：叶绿素含量高，ExG 值高且分布均匀。
"""
from __future__ import annotations

import io
import logging

import numpy as np
from PIL import Image, ImageOps

log = logging.getLogger(__name__)

LABELS = ("正常叶片", "稻瘟病", "白叶枯病", "纹枯病", "未知/需复核")

# 判据阈值。全部集中在这里，方便用真实样张标定（见 scripts/vision_probe.py）。
EXG_LEAF = 18.0          # ExG 高于此值算植被；低于则算背景
MIN_LEAF_RATIO = 0.08    # 叶片占比不足则视为"画面里没有叶子"
NECROSIS_MIN = 0.02      # 坏死/枯白斑占比低于此值视为无病斑证据
YELLOW_ONLY_MAX = 0.10   # 只有黄化且低于此值，仍可判健康；超过则落灰区
EXPOSURE_LOW = 62.0      # 叶片平均亮度低于此值，判据不可靠
EXPOSURE_HIGH = 232.0
MAX_CONF = 0.85          # 基线不给更高置信度，避免盖过深度模型
MIN_CONF = 0.42          # 低于此值直接落灰区


def _to_rgb_array(image: bytes, max_side: int = 640) -> np.ndarray:
    """解码 + 摆正 + 缩放。缩放是为了在树莓派上把单帧控制在几十毫秒。"""
    with Image.open(io.BytesIO(image)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max(im.size) > max_side:
            scale = max_side / max(im.size)
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
        return np.asarray(im, dtype=np.float32)


def _mask_leaf(rgb: np.ndarray) -> np.ndarray:
    """叶片区域。

    只用 ExG 阈值会漏掉病斑——褐色、灰白病斑本身不是绿色，ExG 很低，会被判成
    背景，于是"叶片上的病斑"根本不计入面积。这里先做形态学闭运算把病斑孔洞
    填回叶片，再取叶片外接框，框内除强非植被（蓝天等）外都算叶片。
    """
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    exg = 2.0 * g - r - b
    veg = exg > EXG_LEAF
    if not veg.any():
        return veg

    closed = _close(veg, radius=max(2, int(min(rgb.shape[:2]) * 0.015)))
    rows = np.where(closed.any(axis=1))[0]
    cols = np.where(closed.any(axis=0))[0]
    if rows.size == 0 or cols.size == 0:
        return closed

    box = np.zeros_like(closed)
    box[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1] = True
    # 框内保留：闭合掩码 或 不像天空的像素（蓝远高于绿的多半是天）
    not_sky = ~((b > g * 1.25) & (b > r * 1.15))
    return (closed | (box & not_sky)) & (exg > -40)


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(max(0, radius)):
        out = (
            out
            | np.roll(out, 1, 0)
            | np.roll(out, -1, 0)
            | np.roll(out, 1, 1)
            | np.roll(out, -1, 1)
        )
    return out


def _close(mask: np.ndarray, radius: int) -> np.ndarray:
    """闭运算：先膨胀后腐蚀。把叶片内部的小孔（病斑）并进叶片。"""
    return ~_dilate(~_dilate(mask, radius), radius)


def _segment(rgb: np.ndarray, leaf: np.ndarray) -> dict[str, float]:
    """把叶片像素分成健康 / 褐变 / 枯白 / 黄化四类，返回各自占比。"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    total = r + g + b + 1e-6
    lum = total / 3.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / (mx + 1e-6)

    # 褐变：红明显压过绿、绿又高于蓝（红棕/褐色），且不是高亮区
    brown = _brown_mask(rgb)
    # 枯白：低饱和 + 高亮，稻白叶枯后期与稻瘟病斑中心都是这个色
    white = (sat < 0.18) & (lum > 172)
    # 黄化：红绿接近且都远高于蓝（黄），亮度中等以上
    yellow = (r > g * 0.98) & (g > b * 1.28) & (lum > 132) & (~brown)

    n = float(leaf.sum()) + 1e-6
    return {
        "leafRatio": float(leaf.mean()),
        "brown": float((brown & leaf).sum()) / n,
        "white": float((white & leaf).sum()) / n,
        "yellow": float((yellow & leaf).sum()) / n,
        "meanLum": float(lum[leaf].mean()) if leaf.any() else 0.0,
        "meanExg": float((2.0 * g - r - b)[leaf].mean()) if leaf.any() else 0.0,
    }


def _brown_mask(rgb: np.ndarray) -> np.ndarray:
    """褐色像素。红明显压过绿是关键，阈值 1.22 用于把黄色（R≈G）排除在外。"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = (r + g + b) / 3.0
    return (r > g * 1.22) & (g > b * 1.02) & (lum < 198)


def _lesion_shape(rgb: np.ndarray, leaf: np.ndarray) -> dict[str, float]:
    """病斑的空间形态。

    区分四类病害最有用的不是"病斑有多少"，而是"病斑有多大"：
      稻瘟病的梭形斑小而散，最密的 1/16 格子里覆盖率也上不去；
      纹枯病的云纹斑连成大片，最密格子里几乎铺满。
    所以用 peak（最密格子覆盖率）当主判据：低=碎斑，高=连片。
    """
    brown = _brown_mask(rgb) & leaf
    if brown.sum() < 40:
        return {"blobs": 0.0, "edgeDensity": 0.0, "peak": 0.0}

    m = brown.astype(np.uint8)
    edges = np.abs(np.diff(m, axis=0)).sum() + np.abs(np.diff(m, axis=1)).sum()
    # 归一化：一整块圆形病斑的界跳变数约为 4*sqrt(area)，以此为 1.0，
    # 碎斑会明显超过 1（内部也被边包围），所以上限截断到 1。
    area = float(brown.sum())
    density = min(1.0, float(edges) / (4.0 * np.sqrt(area) + 1e-6))

    # 16x16 网格：blobs 统计有病斑的格子数，peak 统计最密格子的覆盖率
    h, w = m.shape
    gy, gx = max(1, h // 16), max(1, w // 16)
    cells = m[: gy * 16, : gx * 16].reshape(16, gy, 16, gx).mean(axis=(1, 3))
    return {"blobs": float((cells > 0.12).sum()), "edgeDensity": density, "peak": float(cells.max())}


def _softmax(scores: dict[str, float], temp: float = 0.35) -> dict[str, float]:
    keys = list(scores)
    vals = np.array([scores[k] for k in keys], dtype=np.float64)
    vals = vals / max(temp, 1e-6)
    vals -= vals.max()
    exp = np.exp(vals)
    probs = exp / exp.sum()
    return {k: float(p) for k, p in zip(keys, probs)}


class HeuristicVision:
    """颜色 + 形态的规则分类器。特征是真实计算的，结论可复算、可解释。"""

    name = "heuristic-v1"

    def __init__(self, max_conf: float = MAX_CONF, min_conf: float = MIN_CONF) -> None:
        self.max_conf = max_conf
        self.min_conf = min_conf

    def explain(self, image: bytes) -> dict:
        """返回中间量，供 /api/vision/probe 与标定脚本查看。"""
        rgb = _to_rgb_array(image)
        leaf = _mask_leaf(rgb)
        feat = _segment(rgb, leaf)

        if feat["leafRatio"] < MIN_LEAF_RATIO:
            return {"reason": "叶片占比不足", "features": feat, "verdict": "未知/需复核"}

        shape = _lesion_shape(rgb, leaf)
        necrosis = feat["brown"] + feat["white"]   # 真正的坏死 / 枯白斑
        disease = necrosis + feat["yellow"]
        feat.update(shape)
        feat["necrosis"] = necrosis
        feat["disease"] = disease

        # 判据分三段：没有坏死斑 → 健康；只有黄化 → 不下病害结论（可能是成熟、
        # 缺氮或药害）；有坏死斑 → 按颜色与形态分病种。
        if necrosis < NECROSIS_MIN and disease < YELLOW_ONLY_MAX:
            base = {"正常叶片": 1.0, "稻瘟病": 0.03, "白叶枯病": 0.02, "纹枯病": 0.02}
            probs = _softmax(base, temp=0.2)
            probs["正常叶片"] = min(self.max_conf, 0.60 + (NECROSIS_MIN - necrosis) * 8.0)
            note = "叶片内未检出坏死斑"
        elif necrosis < NECROSIS_MIN:
            # 只有黄化：纹枯早期、成熟期、缺氮都可能，不能下病害结论
            return {
                "features": feat,
                "probabilities": {"正常叶片": 0.25, "稻瘟病": 0.25, "白叶枯病": 0.25, "纹枯病": 0.25},
                "verdict": "未知/需复核",
                "confidence": 0.0,
                "note": "画面以黄化为主但没有坏死斑，可能是生理性黄化或纹枯早期，需人工确认",
            }
        else:
            # 三类病各有一条主证据 + 一条形态证据。形态上最硬的判据是病斑尺度：
            #   稻瘟：斑小散落 → peak 低
            #   纹枯：云纹连片 → peak 高，且伴黄化
            #   白叶枯：沿叶脉成条、成大块枯白 → peak 高但白而非褐
            peak = shape["peak"]
            fragmentation = shape["blobs"] / 60.0 * 0.5 + shape["edgeDensity"] * 0.5
            base = {
                "正常叶片": 0.05,
                "稻瘟病": 0.50 * min(1.0, feat["brown"] / 0.08) + 0.50 * (1.0 - peak),
                "白叶枯病": 0.55 * min(1.0, feat["white"] / 0.15) + 0.20 * peak,
                "纹枯病": 0.50 * min(1.0, feat["yellow"] / 0.20)
                + 0.40 * peak * min(1.0, (feat["yellow"] + feat["brown"]) / 0.12)
                + 0.10 * fragmentation,
            }
            probs = _softmax(base, temp=0.30)
            note = ""

        best = max(("正常叶片", "稻瘟病", "白叶枯病", "纹枯病"), key=lambda k: probs[k])
        conf = probs[best]

        # 证据强度：病斑面积越大越可信，但小面积典型斑也不该被判死。
        # 0.70 是底，2.6 是面积权重——3% 的病斑面积已经能给出可用置信度。
        if best != "正常叶片":
            conf *= min(1.0, 0.70 + disease * 2.6)
        if feat["meanLum"] < EXPOSURE_LOW or feat["meanLum"] > EXPOSURE_HIGH:
            conf *= 0.7

        conf = float(min(self.max_conf, max(0.05, conf)))
        if conf < self.min_conf:
            best = "未知/需复核"
            note = note or "证据不足，置信度低于拒识阈值"

        return {"features": feat, "probabilities": probs, "verdict": best, "confidence": conf, "note": note}

    async def predict(self, image: bytes):
        from .vision import VisionResult

        try:
            out = self.explain(image)
        except Exception as exc:  # 解码失败等异常不该让整条链路 500
            log.warning("基线分类失败：%s", exc)
            return VisionResult(category="未知/需复核", confidence=0.0, model=self.name)

        probs = dict(out.get("probabilities") or {})
        probs["未知/需复核"] = 1.0 - sum(probs.values()) if probs else 1.0
        return VisionResult(
            category=out["verdict"],
            confidence=out.get("confidence", 0.0),
            probs={k: round(v, 4) for k, v in probs.items()},
            model=self.name,
        )

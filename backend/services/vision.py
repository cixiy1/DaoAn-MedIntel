"""视觉层：叶片病害分类。

接口 `VisionService` 只有一个方法，方便替换实现：
  - `OnnxVision`     ：有权重时的主路径，权重放到 backend/models/ 即自动启用；
  - `HeuristicVision`：无权重时的真实基线（颜色 + 形态，见 heuristic_vision.py）；
  - `MockVision`     ：只在显式设置 VISION_MODE=mock 时使用，固定返回，供回归测试。

约定：不做文件校验、不写数据库，这些属于接入层与数据层，由上层编排。
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

log = logging.getLogger(__name__)

# 五分类标签，顺序即模型输出顺序，改动需同步重训
LABELS = ("正常叶片", "稻瘟病", "白叶枯病", "纹枯病", "未知/需复核")


@dataclass
class VisionResult:
    category: str
    confidence: float
    probs: dict[str, float] = field(default_factory=dict)
    model: str = "mock"


@runtime_checkable
class VisionService(Protocol):
    async def predict(self, image: bytes) -> VisionResult: ...


class MockVision:
    """演示实现：固定返回稻瘟病 0.91。

    不按图片哈希随机，是为了让评审现场每次复现同一结果；
    真实可信度标定在接权重后按测试集做（见 TODO 第六项）。
    """

    name = "mock"

    async def predict(self, image: bytes) -> VisionResult:
        return VisionResult(
            category="稻瘟病",
            confidence=0.91,
            probs={"正常叶片": 0.02, "稻瘟病": 0.91, "白叶枯病": 0.04, "纹枯病": 0.02, "未知/需复核": 0.01},
            model="mock",
        )


def build_vision(model_path: str, threshold: float, mode: str = "auto") -> VisionService:
    """按优先级装配：显式 mock > 真实权重 > 基线。

    `mode` 支持 auto / onnx / heuristic / mock。auto 下找不到权重不会退化成一个
    对任何图片都给同一答案的空壳，而是切到真实计算的基线分类器，并在接口响应里
    标明 `model` 字段——前端据此提示"未加载深度模型"。
    """
    mode = (mode or "auto").strip().lower()
    if mode == "mock":
        log.warning("视觉层被显式设置为 mock：结果固定，仅供回归测试")
        return MockVision()

    if mode in ("auto", "onnx") and os.path.isfile(model_path):
        try:
            from .onnx_vision import OnnxVision

            return OnnxVision(model_path, threshold)
        except Exception as exc:  # 缺 onnxruntime / 权重损坏，都不该让服务起不来
            log.warning("加载视觉模型失败（%s），改用基线分类器", exc)
    elif mode == "onnx":
        log.warning("指定 onnx 但权重不存在（%s），改用基线分类器", model_path)
    elif mode == "auto":
        log.info("未找到视觉权重（%s），使用基线分类器 heuristic-v1", model_path)

    from .heuristic_vision import HeuristicVision

    return HeuristicVision()

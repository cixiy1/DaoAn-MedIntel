"""ONNX Runtime 推理实现（视觉层真实版）。

启用条件：`backend/models/rice_cls.onnx` 存在，且装了 onnxruntime + numpy + pillow。
权重不存在时不会加载本模块，服务照常以 mock 运行（见 vision.build_vision）。

注意：本文件尚未在真实权重上跑过，接入权重后需按测试集回填准确率与阈值。
"""
from __future__ import annotations

import io
import time

import numpy as np
import onnxruntime as ort
from PIL import Image

from .vision import LABELS, VisionResult

# ImageNet 归一化参数（模型按迁移学习训练，保持同一预处理）
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class OnnxVision:
    name = "onnx"

    def __init__(self, model_path: str, threshold: float, size: int = 224) -> None:
        self.threshold = threshold
        self.size = size
        self._session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name

    async def predict(self, image: bytes) -> VisionResult:
        # 推理本身是同步阻塞的，但单张 CPU 推理在树莓派上也只百毫秒级，
        # 为避免引入线程池复杂度，这里直接同步执行。
        started = time.perf_counter()
        probs = self._forward(image)
        top = int(np.argmax(probs))
        label = LABELS[top] if top < len(LABELS) else "未知/需复核"
        confidence = float(probs[top])
        if confidence < self.threshold:
            label = "未知/需复核"
        return VisionResult(
            category=label,
            confidence=round(confidence, 4),
            probs={name: round(float(probs[i]), 4) for i, name in enumerate(LABELS)},
            model=f"onnx:{self.size}px/{time.perf_counter() - started:.3f}s",
        )

    def _forward(self, image: bytes) -> np.ndarray:
        img = Image.open(io.BytesIO(image)).convert("RGB").resize((self.size, self.size))
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - _MEAN) / _STD
        arr = np.transpose(arr, (2, 0, 1))[None, ...]
        logits = self._session.run(None, {self._input: arr})[0][0]
        return _softmax(logits)


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x))
    return e / e.sum()

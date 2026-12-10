"""分割推理：把一帧 BGR 图变成一组病害实例。

三档实现，装配时按权重与依赖自动选：
    UltralyticsSegmenter  装了 ultralytics 且有权重 .pt，最省事（开发机用）
    OnnxSegmenter         只有 .onnx 权重，用 onnxruntime 跑，树莓派上走这条
    MockSegmenter         什么权重都没有时的占位，固定形状的框，只为让链路能跑通

统一输出 `SegResult`：实例的框、类别、置信度、掩膜多边形、面积占比。
坐标一律归一化到 0–1，客户端按控件尺寸乘回去，不依赖分辨率。
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np

from .labels import describe, is_noise

log = logging.getLogger(__name__)

# 分割模型输出的掩膜原型边长 = imgsz / 4，YOLOv8-seg 固定 32 通道
MASK_DIM = 32
MASK_RATIO = 4


@dataclass
class Instance:
    cls_id: int
    raw_name: str
    name: str
    kind: str
    advice: str
    conf: float
    # 归一化 xyxy
    bbox: tuple[float, float, float, float]
    area: float                      # 掩膜面积 / 整帧面积
    polygon: list[list[float]] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "cls": self.cls_id,
            "raw": self.raw_name,
            "name": self.name,
            "kind": self.kind,
            "conf": round(self.conf, 4),
            "bbox": [round(v, 4) for v in self.bbox],
            "area": round(self.area, 4),
            "polygon": [[round(x, 4), round(y, 4)] for x, y in self.polygon],
        }


@dataclass
class SegResult:
    instances: list[Instance]
    model: str
    ms: float
    size: tuple[int, int]            # (w, h)

    def as_dict(self) -> dict:
        return {
            "model": self.model,
            "infer_ms": round(self.ms, 1),
            "frame": {"w": self.size[0], "h": self.size[1]},
            "objects": [i.as_dict() for i in self.instances],
        }


@runtime_checkable
class Segmenter(Protocol):
    name: str

    def infer(self, frame: np.ndarray) -> SegResult: ...


# ---------------------------------------------------------------------------
# 公共后处理
# ---------------------------------------------------------------------------
def _letterbox(frame: np.ndarray, size: int) -> tuple[np.ndarray, float, int, int]:
    """等比缩放 + 灰边填充到 size×size，返回图、缩放比、左右/上下填充量。"""
    import cv2

    h, w = frame.shape[:2]
    ratio = min(size / w, size / h)
    nw, nh = int(round(w * ratio)), int(round(h * ratio))
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    dx, dy = (size - nw) // 2, (size - nh) // 2
    canvas[dy:dy + nh, dx:dx + nw] = resized
    return canvas, ratio, dx, dy


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thres: float) -> list[int]:
    """纯 numpy NMS：只需要按分数排一遍序，再两两算 IoU，实例数很少，够用。"""
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        iou = inter / np.maximum(area_i + area_r - inter, 1e-9)
        order = rest[iou <= iou_thres]
    return keep


def _polygon(mask: np.ndarray, max_points: int = 28) -> list[list[float]]:
    """掩膜 → 归一化多边形。取最大轮廓并抽稀，点太多在网络上传不划算。"""
    try:
        import cv2
    except Exception:
        return []
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    cnt = max(contours, key=cv2.contourArea)
    if cv2.contourArea(cnt) < 8:
        return []
    eps = 0.01 * cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, eps, True).reshape(-1, 2)
    if len(approx) > max_points:
        step = int(np.ceil(len(approx) / max_points))
        approx = approx[::step]
    h, w = mask.shape[:2]
    return [[float(x) / w, float(y) / h] for x, y in approx]


# ---------------------------------------------------------------------------
# ultralytics 实现（.pt，开发机验证用）
# ---------------------------------------------------------------------------
class UltralyticsSegmenter:
    name = "ultralytics"

    # 构造：加载 .pt，读模型自带的类名表
    def __init__(self, model_path: str, conf: float, iou: float, imgsz: int) -> None:
        from ultralytics import YOLO

        self.model = YOLO(model_path)
        self.conf, self.iou, self.imgsz = conf, iou, imgsz
        self.names = {int(k): str(v) for k, v in (self.model.names or {}).items()}
        self.name = f"yolov8-seg:{os.path.basename(model_path)}"
        log.info("分割模型已加载（ultralytics）：%s，类别 %d 个", model_path, len(self.names))

    # 单帧推理：结果直接来自 ultralytics，掩膜仍在输入分辨率上
    def infer(self, frame: np.ndarray) -> SegResult:
        t0 = time.perf_counter()
        results = self.model.predict(
            frame, conf=self.conf, iou=self.iou, imgsz=self.imgsz, verbose=False, retina_masks=False
        )
        ms = (time.perf_counter() - t0) * 1000
        h, w = frame.shape[:2]
        out: list[Instance] = []
        if not results:
            return SegResult([], self.name, ms, (w, h))

        r = results[0]
        boxes = r.boxes
        if boxes is None or len(boxes) == 0:
            return SegResult([], self.name, ms, (w, h))

        masks = r.masks.data.cpu().numpy() if r.masks is not None else None
        xyxy = boxes.xyxy.cpu().numpy()
        cls_ids = boxes.cls.cpu().numpy().astype(int)
        confs = boxes.conf.cpu().numpy()

        for idx in range(len(xyxy)):
            raw = self.names.get(int(cls_ids[idx]), str(cls_ids[idx]))
            if is_noise(raw):
                continue
            cn, kind, advice = describe(raw)
            poly: list[list[float]] = []
            area = 0.0
            if masks is not None and idx < len(masks):
                m = masks[idx]
                mh, mw = m.shape[:2]
                # 掩膜是输入尺度（letterbox 后），先缩到原图尺寸再算占比
                import cv2

                m_full = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST) > 0.5
                area = float(m_full.mean())
                poly = _polygon(m_full)
            x1, y1, x2, y2 = xyxy[idx]
            out.append(
                Instance(
                    cls_id=int(cls_ids[idx]),
                    raw_name=raw,
                    name=cn,
                    kind=kind,
                    advice=advice,
                    conf=float(confs[idx]),
                    bbox=(float(x1) / w, float(y1) / h, float(x2) / w, float(y2) / h),
                    area=area,
                    polygon=poly,
                )
            )
        return SegResult(out, self.name, ms, (w, h))


# ---------------------------------------------------------------------------
# ONNX 实现（树莓派主路径）
# ---------------------------------------------------------------------------
class OnnxSegmenter:
    """YOLOv8-seg 的 ONNX 后处理。

    两个输出：
        output0 (1, 4+nc+32, N)  框(cx,cy,w,h) + 各类分数 + 32 维掩膜系数
        output1 (1, 32, imgsz/4, imgsz/4)  掩膜原型
    实例掩膜 = sigmoid(系数 @ 原型)，在原型分辨率上算，再缩回原图。
    """

    name = "onnx"

    # 构造：加载 onnxruntime 会话，类名表从同名 .json / .txt 读，读不到就用索引
    def __init__(self, model_path: str, conf: float, iou: float, imgsz: int) -> None:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # 线程数按物理核心给，但封顶 4：树莓派 5 就是四核，开发机给 10 个线程
        # 会让每个算子都开一组自旋线程，CPU 被吃满而单帧反而更慢。
        opts.intra_op_num_threads = min(4, max(1, (os.cpu_count() or 2)))
        # 推理频率只有几帧/秒，两次调用之间没有活干，自旋纯属烧 CPU
        for key in ("session.intra_op.allow_spinning", "session.inter_op.allow_spinning"):
            opts.add_session_config_entry(key, "0")
        self.sess = ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])
        self.input_name = self.sess.get_inputs()[0].name
        self.conf, self.iou, self.imgsz = conf, iou, imgsz
        self.names = _load_names(model_path)
        self.name = f"yolov8-seg-onnx:{os.path.basename(model_path)}"
        log.info("分割模型已加载（onnxruntime）：%s，类别 %d 个", model_path, len(self.names))

    # 单帧推理
    def infer(self, frame: np.ndarray) -> SegResult:
        import cv2

        h, w = frame.shape[:2]
        canvas, ratio, dx, dy = _letterbox(frame, self.imgsz)
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.ascontiguousarray(blob.transpose(2, 0, 1)[None])

        t0 = time.perf_counter()
        outs = self.sess.run(None, {self.input_name: blob})
        ms = (time.perf_counter() - t0) * 1000

        pred, protos = outs[0], outs[1]
        # (1, 4+nc+32, N) → (N, 4+nc+32)
        pred = np.squeeze(pred, 0).T
        n_cls = pred.shape[1] - 4 - MASK_DIM
        if n_cls <= 0:
            return SegResult([], self.name, ms, (w, h))

        scores_all = pred[:, 4:4 + n_cls]
        cls_ids = scores_all.argmax(1)
        confs = scores_all[np.arange(len(scores_all)), cls_ids]
        keep = confs >= self.conf
        if not keep.any():
            return SegResult([], self.name, ms, (w, h))

        boxes = pred[keep, :4]
        coeffs = pred[keep, 4 + n_cls:]
        cls_ids, confs = cls_ids[keep], confs[keep]

        # cxcywh → xyxy（letterbox 坐标）
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2

        picked = _nms(xyxy, confs, self.iou)
        if not picked:
            return SegResult([], self.name, ms, (w, h))
        xyxy, confs, cls_ids, coeffs = xyxy[picked], confs[picked], cls_ids[picked], coeffs[picked]

        protos = np.squeeze(protos, 0).reshape(MASK_DIM, -1)      # (32, H*W)
        masks = 1.0 / (1.0 + np.exp(-(coeffs @ protos)))          # (N, H*W)
        mh = mw = int(round(np.sqrt(masks.shape[1])))

        instances: list[Instance] = []
        for i in range(len(xyxy)):
            raw = self.names.get(int(cls_ids[i]), str(int(cls_ids[i])))
            if is_noise(raw):
                continue
            # 还原到原图坐标
            x1 = (xyxy[i, 0] - dx) / ratio
            y1 = (xyxy[i, 1] - dy) / ratio
            x2 = (xyxy[i, 2] - dx) / ratio
            y2 = (xyxy[i, 3] - dy) / ratio
            x1, x2 = np.clip([x1, x2], 0, w)
            y1, y2 = np.clip([y1, y2], 0, h)
            if x2 - x1 < 2 or y2 - y1 < 2:
                continue

            # 掩膜只在框内有效。不按框裁就放大到整图，面积会虚高到接近 100%，
            # 一个指甲大的斑点也会被算成整片叶子。
            scale = mh / float(self.imgsz)
            bx1 = max(0, min(mw, int(np.floor(xyxy[i, 0] * scale))))
            by1 = max(0, min(mh, int(np.floor(xyxy[i, 1] * scale))))
            bx2 = max(0, min(mw, int(np.ceil(xyxy[i, 2] * scale))))
            by2 = max(0, min(mh, int(np.ceil(xyxy[i, 3] * scale))))
            crop = masks[i].reshape(mh, mw)[by1:by2, bx1:bx2]
            if crop.size == 0:
                continue
            # 掩膜直接缩放到框在原图里的尺寸，省掉一次 640×640 的中转
            ix1, iy1 = int(round(x1)), int(round(y1))
            ix2, iy2 = int(round(x2)), int(round(y2))
            tw, th = max(1, ix2 - ix1), max(1, iy2 - iy1)
            patch = cv2.resize(crop, (tw, th), interpolation=cv2.INTER_LINEAR) > 0.5
            full = np.zeros((h, w), dtype=bool)
            sx1, sy1 = max(0, ix1), max(0, iy1)
            sx2, sy2 = min(w, ix1 + tw), min(h, iy1 + th)
            if sx2 <= sx1 or sy2 <= sy1:
                continue
            full[sy1:sy2, sx1:sx2] = patch[sy1 - iy1:sy2 - iy1, sx1 - ix1:sx2 - ix1]
            area = float(full.mean())
            cn, kind, advice = describe(raw)
            instances.append(
                Instance(
                    cls_id=int(cls_ids[i]),
                    raw_name=raw,
                    name=cn,
                    kind=kind,
                    advice=advice,
                    conf=float(confs[i]),
                    bbox=(float(x1) / w, float(y1) / h, float(x2) / w, float(y2) / h),
                    area=area,
                    polygon=_polygon(full),
                )
            )

        instances.sort(key=lambda s: s.area, reverse=True)
        return SegResult(instances, self.name, ms, (w, h))


# ---------------------------------------------------------------------------
# 占位实现
# ---------------------------------------------------------------------------
class MockSegmenter:
    """没有权重时的占位：给出一个位置轻微漂移的框。

    存在的意义是让采集、推流、客户端叠加、问答上下文这几段能先联调，
    不是冒充模型。客户端会在结果里看到 model=mock，界面据此提示。
    """

    name = "mock"

    def __init__(self) -> None:
        self._t = 0

    # 造一个随时间轻微移动的实例，避免画面完全静止看不出链路是否在跑
    def infer(self, frame: np.ndarray) -> SegResult:
        h, w = frame.shape[:2]
        self._t = (self._t + 1) % 240
        phase = self._t / 240.0
        cx = 0.42 + 0.10 * np.sin(phase * 2 * np.pi)
        cy = 0.52 + 0.06 * np.cos(phase * 2 * np.pi)
        bw, bh = 0.26, 0.20
        x1, y1 = max(0.0, cx - bw / 2), max(0.0, cy - bh / 2)
        x2, y2 = min(1.0, cx + bw / 2), min(1.0, cy + bh / 2)
        conf = 0.62 + 0.18 * abs(np.sin(phase * 3))
        cn, kind, advice = describe("rice blast")
        inst = Instance(
            cls_id=0,
            raw_name="rice blast",
            name=cn,
            kind=kind,
            advice=advice,
            conf=float(conf),
            bbox=(x1, y1, x2, y2),
            area=float((x2 - x1) * (y2 - y1) * 0.55),
            polygon=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
        )
        return SegResult([inst], self.name, 0.0, (w, h))


# ---------------------------------------------------------------------------
# 装配
# ---------------------------------------------------------------------------
# 类名表：优先同目录同名 .json（{id: name} 或 [name, ...]），其次 .txt（每行一个）
def _load_names(model_path: str) -> dict[int, str]:
    import json

    base, _ = os.path.splitext(model_path)
    for ext in (".json", ".txt"):
        path = base + ext
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                if ext == ".json":
                    data = json.load(f)
                    if isinstance(data, dict):
                        return {int(k): str(v) for k, v in data.items()}
                    if isinstance(data, list):
                        return {i: str(v) for i, v in enumerate(data)}
                else:
                    names = [line.strip() for line in f if line.strip()]
                    return {i: n for i, n in enumerate(names)}
        except Exception as exc:
            log.warning("读类名表失败（%s）：%s", path, exc)
    return {}


# 按「显式指定 > 权重存在 > 依赖可用」的顺序选实现，选不到就占位
def build_segmenter(kind: str, model_path: str, conf: float, iou: float, imgsz: int) -> Segmenter:
    kind = (kind or "auto").strip().lower()

    if kind == "mock":
        log.warning("分割推理被显式设为 mock：只出占位框，不产生真实结论")
        return MockSegmenter()

    if os.path.isfile(model_path):
        ext = os.path.splitext(model_path)[1].lower()
        if kind in ("auto", "onnx") and ext == ".onnx":
            try:
                return OnnxSegmenter(model_path, conf, iou, imgsz)
            except Exception as exc:
                log.warning("ONNX 分割模型加载失败（%s），继续尝试其他实现", exc)
        if kind in ("auto", "ultralytics") and ext in (".pt", ".pth"):
            try:
                return UltralyticsSegmenter(model_path, conf, iou, imgsz)
            except Exception as exc:
                log.warning("ultralytics 分割模型加载失败（%s）", exc)
    else:
        log.info("未找到分割权重（%s），使用占位实现", model_path)

    log.warning("当前没有可用的分割模型，实时链路将只给出占位框")
    return MockSegmenter()

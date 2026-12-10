"""实时管线：一路取帧、一路推理，两条线程共享「最新一帧 + 最新结果」。

为什么要分开：Pi 5 上跑 640 的 YOLOv8n-seg，单帧推理 200–500ms，画面却要 20fps
才不卡。所以取帧与推流不推理，推理只吃「最新那一帧」，落后就丢——宁可结果旧一点，
也不能让画面等着推理。这是实时系统的常规取舍，不是偷懒。

对外只暴露 wait_jpeg（推流用）、latest（结果用）、snapshot（单张带框图）。
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

import numpy as np

from .camera_stream import FrameStream
from .labels import severity
from .segmenter import Segmenter

log = logging.getLogger(__name__)

# MJPEG 的分块边界，客户端按这个切帧
BOUNDARY = b"--frame\r\n"


class LivePipeline:
    """采集 + 推理的共享状态。一个进程一个实例。

    取帧与推理都延迟到 start()：导入或建应用时不该去碰摄像头，也不该加载模型——
    单元测试、命令行自检、只跑接口的场景都不需要硬件。
    """

    # 构造：只存装配方式，不碰硬件
    def __init__(
        self,
        stream_factory,
        segmenter_factory,
        *,
        jpeg_quality: int = 78,
        stream_fps: int = 20,
        infer_fps: float = 6.0,
        max_instances: int = 20,
    ) -> None:
        self._stream_factory = stream_factory
        self._segmenter_factory = segmenter_factory
        self.stream: FrameStream | None = None
        self.segmenter: Segmenter | None = None
        self.jpeg_quality = jpeg_quality
        self.stream_fps = max(1, stream_fps)
        self.infer_fps = max(0.5, infer_fps)
        self.max_instances = max_instances

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._frame: np.ndarray | None = None
        self._jpeg = b""
        self._seq = 0
        self._result: dict = {}
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

        self._infer_ms: deque[float] = deque(maxlen=30)
        self._infer_times: deque[float] = deque(maxlen=30)
        self._frame_times: deque[float] = deque(maxlen=30)
        # 清晰度（Laplacian 方差）：IMX219 是固定焦距、无对焦马达，
        # 镜头靠螺纹物理调焦，这个值用来给手动对焦做实时反馈。
        self._sharpness = 0.0
        self._sharp_at = 0.0
        self._errors = 0
        self._started_at = 0.0
        self._open_error = ""

    # -- 生命周期 ---------------------------------------------------------
    # 起硬件 + 模型 + 两条守护线程；重复调用无副作用
    def start(self) -> None:
        if self._threads:
            return
        try:
            self.stream = self._stream_factory()
            self.segmenter = self._segmenter_factory()
        except Exception as exc:
            self._open_error = f"{type(exc).__name__}: {exc}"
            log.error("实时管线启动失败：%s", self._open_error)
            return

        self._started_at = time.time()
        self._stop.clear()
        self._threads = [
            threading.Thread(target=self._capture_loop, name="live-capture", daemon=True),
            threading.Thread(target=self._infer_loop, name="live-infer", daemon=True),
        ]
        for t in self._threads:
            t.start()
        log.info("实时管线已启动：stream=%s infer=%s", self.stream.name, self.segmenter.name)

    # 停线程并关设备；超时就不等了，守护线程随进程退出
    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=1.5)
        self._threads = []
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass

    # -- 取帧 -------------------------------------------------------------
    # 按 stream_fps 节流地读帧、编 JPEG，唤醒所有等帧的客户端
    def _capture_loop(self) -> None:
        import cv2

        interval = 1.0 / self.stream_fps
        while not self._stop.is_set():
            t0 = time.perf_counter()
            frame = self.stream.read()
            if frame is None:
                self._errors += 1
                time.sleep(0.2)
                continue
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality])
            if not ok:
                time.sleep(0.05)
                continue
            with self._cond:
                self._frame = frame
                self._jpeg = buf.tobytes()
                self._seq += 1
                self._frame_times.append(t0)
                self._cond.notify_all()
            # 每 0.5 秒算一次清晰度。只取画面中心 60%：对焦目标通常在中间，
            # 边缘背景的高频纹理会把数值抬上去，反而干扰判断。
            # 先缩到 1/4 再算 Laplacian，Pi 5 上单次约 2ms，不影响 20fps 推流。
            if t0 - self._sharp_at >= 0.5:
                h, w = frame.shape[:2]
                ch, cw = int(h * 0.6), int(w * 0.6)
                y0, x0 = (h - ch) // 2, (w - cw) // 2
                roi = frame[y0:y0 + ch, x0:x0 + cw]
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, (max(1, cw // 4), max(1, ch // 4)), interpolation=cv2.INTER_AREA)
                self._sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                self._sharp_at = t0
            cost = time.perf_counter() - t0
            if cost < interval:
                time.sleep(interval - cost)

    # -- 推理 -------------------------------------------------------------
    # 只吃最新一帧；没新帧就歇着，避免空转把 CPU 吃满
    def _infer_loop(self) -> None:
        last_seq = -1
        interval = 1.0 / self.infer_fps
        while not self._stop.is_set():
            with self._lock:
                frame = None if self._frame is None else self._frame.copy()
                seq = self._seq
            if frame is None or seq == last_seq:
                time.sleep(min(0.05, interval))
                continue

            t0 = time.perf_counter()
            try:
                result = self.segmenter.infer(frame)
                payload = self._build_payload(result, seq, frame.shape)
            except Exception as exc:
                self._errors += 1
                log.warning("推理失败：%s", exc)
                time.sleep(0.2)
                continue
            ms = (time.perf_counter() - t0) * 1000
            self._infer_ms.append(ms)
            self._infer_times.append(t0)

            with self._lock:
                self._result = payload
            last_seq = seq

            cost = time.perf_counter() - t0
            if cost < interval:
                time.sleep(interval - cost)

    # 把 SegResult 整理成客户端直接能用的结构，附带整帧结论
    def _build_payload(self, result, seq: int, shape) -> dict:
        h, w = shape[:2]
        objs = [i.as_dict() for i in result.instances[: self.max_instances]]
        top = result.instances[0] if result.instances else None
        coverage = float(sum(i.area for i in result.instances))
        return {
            "type": "detection",
            "seq": seq,
            "ts": round(time.time(), 3),
            "model": result.model,
            "infer_ms": round(result.ms, 1),
            "frame": {"w": w, "h": h},
            "objects": objs,
            "summary": {
                "label": top.name if top else "未检测到病斑",
                "kind": top.kind if top else "",
                "conf": round(top.conf, 4) if top else 0.0,
                "coverage": round(coverage, 4),
                "severity": severity(coverage) if top else "-",
                "count": len(result.instances),
                "advice": top.advice if top else "",
            },
            "ok": True,
        }

    # -- 对外读取 ---------------------------------------------------------
    # 等一帧比 after_seq 更新的 JPEG；超时返回 None，让生成器自己决定是否继续等
    def wait_jpeg(self, after_seq: int, timeout: float = 2.0) -> tuple[int, bytes] | None:
        with self._cond:
            if self._seq <= after_seq:
                self._cond.wait(timeout)
            if self._seq <= after_seq or not self._jpeg:
                return None
            return self._seq, self._jpeg

    # 最新结果；还没推理过就给一个空壳，客户端不至于拿到 None
    def latest(self) -> dict:
        with self._lock:
            if self._result:
                return self._result
        return {
            "type": "detection",
            "seq": 0,
            "ts": round(time.time(), 3),
            "model": getattr(self.segmenter, "name", "none"),
            "infer_ms": 0.0,
            "frame": {"w": 0, "h": 0},
            "objects": [],
            "summary": {"label": "等待首帧", "kind": "", "conf": 0.0, "coverage": 0.0, "severity": "-", "count": 0, "advice": ""},
            "ok": False,
        }

    # 抓一份「此刻」的画面与结论，供客户端点快门时做详细分析用。
    # 不额外跑推理：直接取最新结果，保证图与结论来自同一帧，seq 对得上。
    def capture(self) -> dict:
        import cv2

        with self._lock:
            frame = None if self._frame is None else self._frame.copy()
            result = dict(self._result)
            seq = self._seq
        if frame is None:
            return {}

        quality = max(85, min(self.jpeg_quality, 88))
        # 回传图是给手机看完就丢的，长边 1280 够用；1920 原图 base64 后单张近 700KB，
        # 一次拍摄要塞两张进 JSON，没必要为看不出的细节付这个体积。
        long_side = max(frame.shape[:2])
        if long_side > 1280:
            scale = 1280 / long_side
            frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        drawn = _draw(frame.copy(), result) if result.get("objects") else frame
        ok_plain, plain = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        ok_drawn, overlay = cv2.imencode(".jpg", drawn, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not ok_plain or not ok_drawn:
            return {}
        return {
            "seq": seq,
            "ts": time.time(),
            "result": result,
            "plain": plain.tobytes(),
            "overlay": overlay.tobytes(),
        }

    # 单张 JPEG，可带检测框与掩膜；用于「拍一张留存」与首屏占位
    def snapshot(self, overlay: bool = True) -> bytes:
        import cv2

        with self._lock:
            frame = None if self._frame is None else self._frame.copy()
            result = self._result
        if frame is None:
            return b""
        if overlay and result.get("objects"):
            frame = _draw(frame, result)
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), max(80, self.jpeg_quality)])
        return buf.tobytes() if ok else b""

    # 运行状态：给设置页与排障用
    def status(self) -> dict:
        now = time.time()
        with self._lock:
            seq = self._seq
            jpeg = len(self._jpeg)
        fps = 0.0
        if len(self._frame_times) >= 2:
            span = self._frame_times[-1] - self._frame_times[0]
            if span > 0:
                fps = (len(self._frame_times) - 1) / span
        infer_ms = sorted(self._infer_ms)
        # 推理帧率按最近若干帧的时间跨度算，不能拿样本数除以开机秒数：
        # 队列有上限，跑满以后分母继续涨，数值会被越摊越小。
        infer_fps = 0.0
        if len(self._infer_times) >= 2:
            span = self._infer_times[-1] - self._infer_times[0]
            if span > 0:
                infer_fps = (len(self._infer_times) - 1) / span
        return {
            "running": bool(self._threads),
            "open_error": self._open_error,
            "stream": self.stream.info() if self.stream else {"backend": "未启动"},
            "segmenter": getattr(self.segmenter, "name", "未加载"),
            "seq": seq,
            "jpeg_bytes": jpeg,
            "stream_fps": round(fps, 1),
            "infer_fps": round(infer_fps, 2),
            "infer_ms_median": round(infer_ms[len(infer_ms) // 2], 1) if infer_ms else 0.0,
            "sharpness": round(self._sharpness, 1),
            "errors": self._errors,
            "uptime_s": round(now - self._started_at, 1) if self._started_at else 0.0,
            "config": {"stream_fps": self.stream_fps, "infer_fps": self.infer_fps, "jpeg_quality": self.jpeg_quality},
        }


# 在帧上画框、类别序号、置信度与掩膜轮廓，给快照用。
# 只画序号不画中文名：OpenCV 的 Hershey 字体没有中文字形，写中文出来是一串问号，
# 类别名交给客户端的列表去显示。
def _draw(frame: np.ndarray, result: dict) -> np.ndarray:
    import cv2

    h, w = frame.shape[:2]
    palette = [(72, 96, 220), (86, 168, 62), (208, 156, 62), (196, 128, 214)]
    for idx, obj in enumerate(result.get("objects", [])):
        color = palette[idx % len(palette)]
        x1, y1, x2, y2 = obj["bbox"]
        p1 = (int(x1 * w), int(y1 * h))
        p2 = (int(x2 * w), int(y2 * h))
        cv2.rectangle(frame, p1, p2, color, 2)
        poly = obj.get("polygon") or []
        if len(poly) >= 3:
            pts = np.array([[int(px * w), int(py * h)] for px, py in poly], dtype=np.int32)
            cv2.polylines(frame, [pts], True, color, 2)
        label = f"#{idx + 1} {obj['conf'] * 100:.0f}%"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (p1[0], max(0, p1[1] - th - 6)), (p1[0] + tw + 8, p1[1]), color, -1)
        cv2.putText(frame, label, (p1[0] + 4, max(12, p1[1] - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return frame

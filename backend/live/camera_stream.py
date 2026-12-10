"""连续取帧。

和 `services/camera.py` 的区别：那边是「要一张图就抓一张」，每次调用都有启动开销
（rpicam-still 起进程约 0.4 秒）；实时链路要的是持续流，所以这里单独做一套：

    PiCameraStream  picamera2 持续流，Pi 上唯一正确的选择，约 25–30fps
    Cv2Stream       USB 摄像头 / 开发机内置摄像头，靠 OpenCV
    MockStream      没有摄像头时的合成画面，让推流与客户端能先联调

对外只有 open / read / close，read 返回 BGR uint8，读不到帧返回 None。
"""
from __future__ import annotations

import logging
import os
import time

import numpy as np

log = logging.getLogger(__name__)

# libcamera 的 AwbMode 枚举，名字 → 编号。只在需要固定色温时用，默认仍走自动。
_AWB_MODES = {
    "incandescent": 1,
    "tungsten": 2,
    "fluorescent": 3,
    "indoor": 4,
    "daylight": 5,
    "cloudy": 6,
}


# 解析 "1.6,1.9" 这种 R,B 增益写法；写错就当没配，不要让服务起不来
def _parse_gains(text: str) -> tuple[float, float] | None:
    if not text:
        return None
    parts = [p for p in text.replace("，", ",").split(",") if p.strip()]
    if len(parts) != 2:
        log.warning("色温增益格式不对：%s（应为 R,B）", text)
        return None
    try:
        r, b = float(parts[0]), float(parts[1])
    except ValueError:
        log.warning("色温增益不是数字：%s", text)
        return None
    if r <= 0 or b <= 0:
        log.warning("色温增益必须为正：%s", text)
        return None
    return (r, b)


class FrameStream:
    """接口约定，子类实现 read()。"""

    name = "none"

    def open(self) -> None:
        raise NotImplementedError

    def read(self) -> np.ndarray | None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def info(self) -> dict:
        return {"backend": self.name}


# ---------------------------------------------------------------------------
# 树莓派：picamera2 持续流
# ---------------------------------------------------------------------------
class PiCameraStream(FrameStream):
    name = "picamera2"

    # 起流：video 配置比 still 配置更适合连续取帧，缓冲 4 帧避免读的时候等
    def __init__(
        self,
        index: int,
        width: int,
        height: int,
        bgr_swap: bool = False,
        awb: str = "auto",
        colour_gains: str = "",
    ) -> None:
        self.index, self.width, self.height = index, width, height
        self.bgr_swap = bgr_swap
        self.awb = (awb or "auto").strip().lower()
        self.colour_gains = (colour_gains or "").strip()
        self.picam = None
        self._rgb = False

    def open(self) -> None:
        from picamera2 import Picamera2

        self.picam = Picamera2(camera_num=self.index)
        try:
            cfg = self.picam.create_video_configuration(
                main={"size": (self.width, self.height), "format": "BGR888"}, buffer_count=4
            )
        except Exception:
            # 老版本 libcamera 不认 BGR888，退到 RGB888 后自己转
            cfg = self.picam.create_video_configuration(
                main={"size": (self.width, self.height), "format": "RGB888"}, buffer_count=4
            )
            self._rgb = True
        self.picam.configure(cfg)
        self._apply_colour()
        self.picam.start()
        time.sleep(0.6)  # 曝光稳定，前几帧通常偏暗
        log.info("picamera2 流已启动：%dx%d camera=%d awb=%s", self.width, self.height, self.index, self.awb)

    # 白平衡：默认交给 libcamera 自动；指定模式或手动增益时才介入。
    # 现场光源偏色（钠灯、暖白 LED、手机屏幕补光）时自动 AWB 会判错色温，
    # 表现是整片发绿或发紫，这时候换成固定模式比继续自动更稳。
    def _apply_colour(self) -> None:
        controls: dict = {}
        awb = self.awb
        if awb in ("auto", "", "on"):
            controls["AwbEnable"] = True
        elif awb in ("off", "fixed", "manual"):
            controls["AwbEnable"] = False
        elif awb in _AWB_MODES:
            controls["AwbEnable"] = True
            controls["AwbMode"] = _AWB_MODES[awb]
        else:
            log.warning("未知白平衡模式 %s，回落自动", awb)
            controls["AwbEnable"] = True

        gains = _parse_gains(self.colour_gains)
        if gains:
            # 手动增益必须关掉自动，否则 libcamera 每帧都会覆盖回去
            controls["AwbEnable"] = False
            controls["ColourGains"] = gains
        if controls:
            self.picam.set_controls(controls)

    # 取一帧；picamera2 自己维护帧缓冲，这里不阻塞等新帧
    def read(self) -> np.ndarray | None:
        if self.picam is None:
            return None
        try:
            arr = self.picam.capture_array("main")
        except Exception as exc:
            log.warning("取帧失败：%s", exc)
            return None
        if arr is None:
            return None
        if self._rgb or self.bgr_swap:
            import cv2

            # Pi 5 + PiSP 实测：create_video_configuration 申请 BGR888 不报错，
            # 但出来的数组是反序的，肤色被渲染成蓝紫、白色区域 R/G 1.29 / B/G 1.54。
            # 这不是白平衡问题，AWB 在反了的通道上估色温，怎么调都错。
            # 用 CAMERA_BGR_SWAP=1 翻回来，白点回到 R/G 1.03 / B/G 1.13。
            arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        return np.ascontiguousarray(arr)

    def close(self) -> None:
        if self.picam is not None:
            try:
                self.picam.stop()
                self.picam.close()
            except Exception:
                pass
            self.picam = None

    def info(self) -> dict:
        return {"backend": self.name, "index": self.index, "size": [self.width, self.height], "awb": self.awb}


# ---------------------------------------------------------------------------
# 通用：OpenCV
# ---------------------------------------------------------------------------
class Cv2Stream(FrameStream):
    name = "opencv"

    def __init__(self, index: int, width: int, height: int) -> None:
        self.index, self.width, self.height = index, width, height
        self.cap = None

    # 打开设备；macOS 上 AVFoundation 比默认后端稳
    def open(self) -> None:
        import cv2

        backend = cv2.CAP_AVFOUNDATION if os.uname().sysname == "Darwin" else cv2.CAP_V4L2
        self.cap = cv2.VideoCapture(self.index, backend)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.index)
        if not self.cap.isOpened():
            raise RuntimeError(f"打不开摄像头 index={self.index}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        log.info("OpenCV 流已打开：camera=%d", self.index)

    def read(self) -> np.ndarray | None:
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return None
        return frame

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def info(self) -> dict:
        return {"backend": self.name, "index": self.index}


# ---------------------------------------------------------------------------
# 兜底：合成画面
# ---------------------------------------------------------------------------
class MockStream(FrameStream):
    """没有摄像头时用一张叶片图 + 缓慢平移，保证画面在动、链路能看出在跑。"""

    name = "mock"

    def __init__(self, demo_path: str, width: int, height: int) -> None:
        self.demo_path = demo_path
        self.width, self.height = width, height
        self.base: np.ndarray | None = None
        self._n = 0

    # 读演示图；没有就画一张带斑点的叶片，不让链路因为缺图直接起不来
    def open(self) -> None:
        img = None
        if self.demo_path and os.path.isfile(self.demo_path):
            import cv2

            img = cv2.imread(self.demo_path)
        if img is None:
            img = _synthetic_leaf(self.width, self.height)
        self.base = _fit(img, self.width, self.height)
        log.info("使用合成画面（无摄像头）：%dx%d", self.width, self.height)

    # 每帧横向平移几个像素，模拟手持晃动
    def read(self) -> np.ndarray | None:
        if self.base is None:
            return None
        self._n += 1
        shift = int(6 * np.sin(self._n / 30.0))
        return np.roll(self.base, shift, axis=1)

    def close(self) -> None:
        self.base = None

    def info(self) -> dict:
        return {"backend": self.name, "demo": os.path.basename(self.demo_path or ""), "synthetic": True}


# 等比缩放到目标尺寸并居中贴到灰底上，避免拉伸变形
def _fit(img: np.ndarray, width: int, height: int) -> np.ndarray:
    import cv2

    h, w = img.shape[:2]
    ratio = min(width / w, height / h)
    resized = cv2.resize(img, (max(1, int(w * ratio)), max(1, int(h * ratio))))
    canvas = np.full((height, width, 3), 32, dtype=np.uint8)
    nh, nw = resized.shape[:2]
    y, x = (height - nh) // 2, (width - nw) // 2
    canvas[y:y + nh, x:x + nw] = resized
    return canvas


# 画一张深绿底 + 浅色叶脉 + 褐色病斑的示意图，纯 numpy，不依赖外部素材
def _synthetic_leaf(width: int, height: int) -> np.ndarray:
    import cv2

    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:] = (28, 46, 32)
    cv2.ellipse(img, (width // 2, height // 2), (int(width * 0.42), int(height * 0.30)), 0, 0, 360, (46, 118, 62), -1)
    cv2.ellipse(img, (width // 2, height // 2), (int(width * 0.40), int(height * 0.28)), 0, 0, 360, (58, 140, 74), 3)
    cv2.line(img, (width // 2, int(height * 0.22)), (width // 2, int(height * 0.78)), (86, 168, 104), 2)
    for i in range(7):
        y = int(height * (0.30 + i * 0.06))
        cv2.line(img, (width // 2, y), (int(width * 0.18), y - 26), (74, 152, 92), 1)
        cv2.line(img, (width // 2, y), (int(width * 0.82), y - 26), (74, 152, 92), 1)
    rng = np.random.default_rng(7)
    for _ in range(14):
        cx = int(rng.integers(int(width * 0.22), int(width * 0.78)))
        cy = int(rng.integers(int(height * 0.28), int(height * 0.72)))
        ax = int(rng.integers(6, 18))
        cv2.ellipse(img, (cx, cy), (ax, max(4, ax // 2)), 0, 0, 360, (52, 78, 122), -1)
    return img


# 装配：picamera2 → OpenCV → 合成画面，前一个起不来就退到下一个
def build_stream(
    mode: str,
    index: int,
    width: int,
    height: int,
    demo_path: str,
    bgr_swap: bool = False,
    awb: str = "auto",
    colour_gains: str = "",
) -> FrameStream:
    mode = (mode or "auto").strip().lower()
    if mode == "off":
        return MockStream(demo_path, width, height)

    if mode in ("auto", "picamera2"):
        try:
            stream = PiCameraStream(index, width, height, bgr_swap, awb, colour_gains)
            stream.open()
            return stream
        except Exception as exc:
            log.info("picamera2 不可用（%s），尝试 OpenCV", exc)
            if mode == "picamera2":
                return MockStream(demo_path, width, height)

    if mode in ("auto", "cli", "opencv"):
        try:
            stream = Cv2Stream(index, width, height)
            stream.open()
            return stream
        except Exception as exc:
            log.info("OpenCV 取流不可用（%s），改用合成画面", exc)

    stream = MockStream(demo_path, width, height)
    stream.open()
    return stream

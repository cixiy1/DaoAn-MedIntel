"""摄像头层：MIPI CSI-2 双目模组的枚举与拍照。

树莓派上按优先级选实现，装配逻辑只在 `build_camera()` 里：
  1. picamera2     —— 官方 Python 库（`apt install python3-picamera2`），
                      双摄用 `Picamera2(camera_num=0/1)` 区分，可直接拿数组；
  2. rpicam-still  —— 命令行（`rpicam-apps` / 老版 `libcamera-still`），
                      双摄用 `--camera 0/1`，不依赖 Python 绑定是否可用；
  3. mock          —— 开发机（macOS 无 CSI 口）返回演示图，状态里标 synthetic，
                      界面会明确提示"未检测到摄像头"，不伪装成真机。

约定：这一层只负责"枚举 + 拍一张 JPEG"，不做文件校验、不落库；
拍到的 bytes 交给上层，走上传照片完全相同的诊断链路（校验 → 识别 → 检索 → 落库）。
所以摄像头只是换了图像来源，安全策略与审计一条都不少。
"""
from __future__ import annotations

import io
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

log = logging.getLogger(__name__)

DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080

# rpicam-still --list-cameras 的输出，例如：
#   0 : imx219 [3280x2464 10-bit] (/base/soc/i2c0mux/i2c@1/imx219@10)
_CAM_LINE = re.compile(r"^\s*(\d+)\s*:\s*(\S+)\s*\[(\d+)x(\d+)", re.MULTILINE)


class CameraUnavailable(RuntimeError):
    """摄像头打不开或拍照失败。message 直接给用户看，hint 给排查方向。"""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint


@dataclass
class CameraInfo:
    index: int
    model: str
    location: str = ""          # 左 / 右 / 前置 / 后置 / 外部
    available: bool = True
    native: str = ""            # 传感器原生分辨率，取不到就留空

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "model": self.model,
            "location": self.location,
            "available": self.available,
            "native": self.native,
        }


@dataclass
class CaptureResult:
    data: bytes
    index: int
    model: str
    backend: str
    width: int
    height: int
    elapsed_ms: int = 0
    synthetic: bool = False

    @property
    def filename(self) -> str:
        """给诊断链路用的文件名。纯 ASCII，避免扩展名/编码校验误判。"""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return f"camera{self.index}-{stamp}.jpg"

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "model": self.model,
            "backend": self.backend,
            "width": self.width,
            "height": self.height,
            "elapsedMs": self.elapsed_ms,
            "synthetic": self.synthetic,
            "fileName": self.filename,
        }


@runtime_checkable
class CameraService(Protocol):
    name: str
    synthetic: bool

    def status(self) -> dict: ...

    def capture(self, index: int = 0) -> CaptureResult: ...


# ---------------------------------------------------------------------------
# 公共工具
# ---------------------------------------------------------------------------
def encode_jpeg(array, quality: int = 92) -> bytes:
    """numpy 数组 → JPEG bytes。Pillow 已在依赖里，树莓派上也是 picamera2 的依赖。"""
    from PIL import Image

    if getattr(array, "ndim", 0) == 2:
        img = Image.fromarray(array.astype("uint8"), mode="L")
    else:
        img = Image.fromarray(array[:, :, :3].astype("uint8"), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _location_label(raw) -> str:
    """libcamera 的 Location 枚举：0 外部 / 1 前置 / 2 后置。双目模组一般是外部。"""
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return ""
    return {0: "外部", 1: "前置", 2: "后置"}.get(value, "")


class _LockMixin:
    """同一路摄像头不能并发打开，用实例锁串行化；抢不到锁直接报"正忙"。"""

    _lock: threading.Lock
    _lock_timeout: float

    def _acquire(self) -> None:
        if not self._lock.acquire(timeout=self._lock_timeout):
            raise CameraUnavailable("摄像头正忙：上一次拍照还没结束，稍后再试")


# ---------------------------------------------------------------------------
# 实现一：picamera2（树莓派首选）
# ---------------------------------------------------------------------------
class Picamera2Camera(_LockMixin):
    name = "picamera2"
    synthetic = False

    def __init__(
        self,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        *,
        warmup: float = 0.35,
        lock_timeout: float = 12.0,
        bgr_swap: bool = False,
    ) -> None:
        from picamera2 import Picamera2  # 延迟导入：开发机没装这个包

        self._cls = Picamera2
        self.width = width
        self.height = height
        self.warmup = warmup
        self.bgr_swap = bgr_swap
        self._lock_timeout = lock_timeout
        self._lock = threading.Lock()
        self._cameras = self._discover()

    def _discover(self) -> list[CameraInfo]:
        try:
            raw = self._cls.global_camera_info()
        except Exception as exc:  # libcamera 未初始化、权限不足等
            raise CameraUnavailable(
                f"libcamera 枚举摄像头失败：{exc.__class__.__name__}: {exc}",
                "确认已装 libcamera-apps / python3-picamera2，且当前用户在 video 组",
            ) from exc
        cameras = []
        for i, item in enumerate(raw or []):
            cameras.append(
                CameraInfo(
                    index=int(item.get("Num", i)),
                    model=str(item.get("Model", "unknown")),
                    location=_location_label(item.get("Location")),
                )
            )
        if not cameras:
            raise CameraUnavailable(
                "libcamera 未发现摄像头",
                "检查 CSI 排线是否插紧、dtparam/camera_auto_detect 配置，跑 `rpicam-hello --list-cameras` 确认",
            )
        return cameras

    def status(self) -> dict:
        return {
            "available": True,
            "backend": self.name,
            "synthetic": False,
            "busy": self._lock.locked(),
            "resolution": f"{self.width}x{self.height}",
            "cameras": [c.as_dict() for c in self._cameras],
            "hint": "",
        }

    def capture(self, index: int = 0) -> CaptureResult:
        self._acquire()
        started = time.time()
        picam = None
        try:
            info = self._pick(index)
            picam = self._cls(camera_num=index)
            config = picam.create_still_configuration(
                main={"size": (self.width, self.height), "format": "RGB888"}
            )
            picam.configure(config)
            picam.start()
            self._tune(picam)
            time.sleep(self.warmup)
            array = picam.capture_array("main")
            if self.bgr_swap and getattr(array, "ndim", 0) == 3:
                array = array[:, :, ::-1]  # 某些传感器给的是 BGR 内存序
            height, width = array.shape[0], array.shape[1]
            return CaptureResult(
                data=encode_jpeg(array),
                index=index,
                model=info.model,
                backend=self.name,
                width=width,
                height=height,
                elapsed_ms=int((time.time() - started) * 1000),
            )
        except CameraUnavailable:
            raise
        except Exception as exc:
            raise CameraUnavailable(
                f"拍照失败：{exc.__class__.__name__}: {exc}",
                "多为相机被占用或排线接触不良；先 `rpicam-hello --list-cameras` 自查，"
                "并确认没有别的进程（如 mjpg-streamer）占着相机",
            ) from exc
        finally:
            if picam is not None:
                for step in (picam.stop, picam.close):
                    try:
                        step()
                    except Exception:
                        pass
            self._lock.release()

    def _pick(self, index: int) -> CameraInfo:
        for cam in self._cameras:
            if cam.index == index:
                return cam
        raise CameraUnavailable(
            f"没有编号 {index} 的摄像头（当前 {len(self._cameras)} 路）",
            f"可选编号：{', '.join(str(c.index) for c in self._cameras)}",
        )

    @staticmethod
    def _tune(picam) -> None:
        """自动对焦模组（Camera Module 3 之类）等一次对焦，定焦模组会抛错，忽略。"""
        try:
            picam.set_controls({"AfMode": 2})  # 2 = Continuous
        except Exception:
            return
        try:
            picam.autofocus_cycle()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 实现二：rpicam-still 命令行（不依赖 Python 绑定）
# ---------------------------------------------------------------------------
class CliCamera(_LockMixin):
    name = "cli"
    synthetic = False
    CANDIDATES = ("rpicam-still", "libcamera-still")

    def __init__(
        self,
        binary: str,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        *,
        delay_ms: int = 900,
        timeout: float = 20.0,
        lock_timeout: float = 12.0,
    ) -> None:
        self.binary = binary
        self.width = width
        self.height = height
        self.delay_ms = delay_ms
        self.timeout = timeout
        self._lock_timeout = lock_timeout
        self._lock = threading.Lock()
        self._cameras = self._discover()

    @classmethod
    def from_system(cls, **kwargs) -> "CliCamera | None":
        for name in cls.CANDIDATES:
            path = shutil.which(name)
            if not path:
                continue
            try:
                return cls(path, **kwargs)
            except CameraUnavailable as exc:
                log.info("%s 存在但不可用：%s", name, exc)
        return None

    def _discover(self) -> list[CameraInfo]:
        try:
            proc = subprocess.run(
                [self.binary, "--list-cameras"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CameraUnavailable(f"无法执行 {self.binary}：{exc}") from exc

        text = f"{proc.stdout}\n{proc.stderr}"
        cameras = [
            CameraInfo(index=int(num), model=model, location="", native=f"{w}x{h}")
            for num, model, w, h in _CAM_LINE.findall(text)
        ]
        if not cameras:
            raise CameraUnavailable(
                f"{os.path.basename(self.binary)} 未列出任何摄像头",
                "检查 CSI 排线 / 摄像头是否被 dtparam 禁用；必要时 `sudo raspi-config` 里启用 Camera",
            )
        return cameras

    def status(self) -> dict:
        return {
            "available": True,
            "backend": self.name,
            "synthetic": False,
            "busy": self._lock.locked(),
            "resolution": f"{self.width}x{self.height}",
            "cameras": [c.as_dict() for c in self._cameras],
            "hint": f"通过 {os.path.basename(self.binary)} 拍照",
        }

    def capture(self, index: int = 0) -> CaptureResult:
        self._acquire()
        started = time.time()
        fd, path = tempfile.mkstemp(prefix="daoan-cam", suffix=".jpg")
        os.close(fd)
        try:
            info = next((c for c in self._cameras if c.index == index), None)
            if info is None:
                raise CameraUnavailable(
                    f"没有编号 {index} 的摄像头（当前 {len(self._cameras)} 路）",
                    f"可选编号：{', '.join(str(c.index) for c in self._cameras)}",
                )
            cmd = [
                self.binary,
                "-n",                                   # 无预览窗口（无桌面也能跑）
                "--camera", str(index),
                "--width", str(self.width),
                "--height", str(self.height),
                "--quality", "92",
                "--timeout", str(self.delay_ms),        # 曝光/白平衡收敛时间
                "-o", path,
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "").strip().splitlines()
                raise CameraUnavailable(
                    f"{os.path.basename(self.binary)} 退出码 {proc.returncode}：{detail[-1] if detail else '无输出'}",
                    "相机可能被占用，或另一路相机正在拍照",
                )
            data = open(path, "rb").read()
            if not data.startswith(b"\xff\xd8"):
                raise CameraUnavailable("拍照结果不是 JPEG，可能写入失败")
            return CaptureResult(
                data=data,
                index=index,
                model=info.model,
                backend=self.name,
                width=self.width,
                height=self.height,
                elapsed_ms=int((time.time() - started) * 1000),
            )
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
            self._lock.release()


# ---------------------------------------------------------------------------
# 实现三：演示（开发机没有 CSI 接口）
# ---------------------------------------------------------------------------
class MockCamera:
    name = "mock"
    synthetic = True

    def __init__(self, demo_path: str = "", width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> None:
        self.width = width
        self.height = height
        self.demo_path = demo_path if demo_path and os.path.isfile(demo_path) else ""
        self._lock = threading.Lock()
        self._lock_timeout = 5.0
        self._cameras = [
            CameraInfo(0, "演示相机 · CSI0（无硬件）", "左", True, "synthetic"),
            CameraInfo(1, "演示相机 · CSI1（无硬件）", "右", True, "synthetic"),
        ]

    def status(self) -> dict:
        return {
            "available": True,
            "backend": self.name,
            "synthetic": True,
            "busy": self._lock.locked(),
            "resolution": f"{self.width}x{self.height}",
            "cameras": [c.as_dict() for c in self._cameras],
            "hint": "未检测到 MIPI CSI 摄像头：返回演示图，仅用于走通界面与链路",
        }

    def capture(self, index: int = 0) -> CaptureResult:
        if not self._lock.acquire(timeout=self._lock_timeout):
            raise CameraUnavailable("摄像头正忙：上一次拍照还没结束")
        started = time.time()
        try:
            info = next((c for c in self._cameras if c.index == index), None)
            if info is None:
                raise CameraUnavailable(
                    f"没有编号 {index} 的摄像头（当前 {len(self._cameras)} 路）",
                    f"可选编号：{', '.join(str(c.index) for c in self._cameras)}",
                )
            # 模拟真实相机的曝光/对焦耗时，避免前端误以为拍立得
            time.sleep(0.4)
            data = self._load()
            return CaptureResult(
                data=data,
                index=info.index,
                model=info.model,
                backend=self.name,
                width=self.width,
                height=self.height,
                elapsed_ms=int((time.time() - started) * 1000),
                synthetic=True,
            )
        finally:
            self._lock.release()

    def _load(self) -> bytes:
        if self.demo_path:
            with open(self.demo_path, "rb") as fh:
                return fh.read()
        # 演示图缺失时自己画一张，保证接口不因资源缺失而挂掉
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (self.width, self.height), (34, 68, 40))
        draw = ImageDraw.Draw(img)
        for y in range(self.height):
            ratio = y / max(1, self.height - 1)
            draw.line([(0, y), (self.width, y)], fill=(int(30 + 40 * ratio), int(90 + 60 * ratio), int(45 + 30 * ratio)))
        draw.text((60, 60), "DaoAn MedIntel · DEMO CAMERA", fill=(240, 240, 230))
        draw.text((60, 96), "No CSI camera detected", fill=(220, 220, 210))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


class NullCamera:
    """CAMERA_MODE=off，或显式指定实现但环境不满足时使用。"""

    name = "off"
    synthetic = False

    def __init__(self, reason: str = "摄像头已关闭（CAMERA_MODE=off）", hint: str = "") -> None:
        self.reason = reason
        self.hint = hint

    def status(self) -> dict:
        return {
            "available": False,
            "backend": self.name,
            "synthetic": False,
            "busy": False,
            "resolution": "",
            "cameras": [],
            "hint": f"{self.reason} {self.hint}".strip(),
        }

    def capture(self, index: int = 0) -> CaptureResult:
        raise CameraUnavailable(self.reason, self.hint)


# ---------------------------------------------------------------------------
# 装配
# ---------------------------------------------------------------------------
def build_camera(
    mode: str = "auto",
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    *,
    demo_path: str = "",
    bgr_swap: bool = False,
) -> CameraService:
    """按 mode 选实现：auto 会依次尝试 picamera2 → rpicam 命令行 → 演示。"""
    mode = (mode or "auto").strip().lower()
    if mode == "off":
        return NullCamera()

    if mode in ("auto", "picamera2"):
        try:
            cam = Picamera2Camera(width, height, bgr_swap=bgr_swap)
            log.info("摄像头：picamera2，%d 路", len(cam.status()["cameras"]))
            return cam
        except Exception as exc:
            if mode == "picamera2":
                log.warning("指定 picamera2 但不可用：%s", exc)
                return NullCamera(f"picamera2 不可用：{exc}", getattr(exc, "hint", ""))
            log.info("picamera2 不可用（%s），尝试 rpicam 命令行", exc)

    if mode in ("auto", "cli"):
        cam = CliCamera.from_system(width=width, height=height)
        if cam is not None:
            log.info("摄像头：%s，%d 路", cam.name, len(cam.status()["cameras"]))
            return cam
        if mode == "cli":
            return NullCamera(
                "未找到可用的 rpicam-still / libcamera-still",
                "apt install rpicam-apps（老系统为 libcamera-apps）",
            )

    log.info("未检测到 CSI 摄像头，摄像头层使用演示图（synthetic）")
    return MockCamera(demo_path, width, height)

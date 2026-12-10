"""稻安智医配置。

开发机（Apple Silicon arm64 macOS）与树莓派（arm64 Linux）架构一致，
同一份配置两处复用。所有可调项都可用环境变量覆盖，便于 systemd 注入。

模块底部保留了 HOST / PORT / DEBUG / DIST_DIR 等旧常量，供既有脚本与
`uvicorn backend.app:app` 的启动方式继续使用；新代码统一走 `load_settings()`。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

# 项目根目录（backend/ 的父目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return int(raw) if raw is not None else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """运行期配置。一个进程一份，装配容器时传给各模块。"""

    # --- 服务 ---
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # --- 目录 ---
    base_dir: str = BASE_DIR
    dist_dir: str = field(default="")
    data_dir: str = field(default="")

    # --- 前端 ---
    frontend_dir: str = ""          # 存放 package.json 的前端工程根目录
    dev_server_port: int = 5173     # --dev 时 vite 监听端口
    dev_server_wait: float = 40.0   # 等待 vite 就绪的秒数上限

    # --- 视觉模型 ---
    model_path: str = ""            # ONNX/TFLite 权重路径；不存在时回落到基线分类器
    vision_mode: str = "auto"       # auto / onnx / heuristic / mock
    confidence_threshold: float = 0.60  # 低于此值判为未知/需复核

    # --- 鉴权与限流 ---
    auth_required: bool = False     # 演示态关闭；上线/比赛态设 AUTH_REQUIRED=1
    auth_secret: str = "daoan-dev-secret-change-me"
    auth_ttl: int = 8 * 3600
    rate_limit_per_min: int = 120
    login_rate_limit_per_min: int = 10

    # --- 云端模型（OpenAI 兼容协议，Qwen / DeepSeek 通用）---
    llm_provider: str = "qwen"
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_backup_provider: str = "deepseek"
    llm_backup_base_url: str = "https://api.deepseek.com/v1"
    llm_backup_api_key: str = ""
    llm_backup_model: str = ""
    llm_timeout: float = 8.0

    # --- 云端视觉复核（灰区样本送 VLM 二次判断）---
    vlm_base_url: str = ""
    vlm_api_key: str = ""
    vlm_model: str = ""

    # --- 灰区区间：本地置信度落在此区间才触发云端复核 ---
    review_low: float = 0.40
    review_high: float = 0.60

    # --- 摄像头（MIPI CSI-2 双目模组）---
    camera_mode: str = "auto"       # auto / picamera2 / cli / mock / off
    camera_index: int = 0           # 默认使用哪一路（双目 0=左、1=右）
    camera_width: int = 1920
    camera_height: int = 1080
    camera_bgr_swap: bool = False   # 拍到红蓝反了才打开
    # 白平衡：auto 交给 libcamera；偏色时改 indoor/daylight/fluorescent/tungsten/cloudy
    camera_awb: str = "auto"
    # 手动色温增益 "R,B"，填了就关掉自动（只有固定色温模式也不对时才用）
    camera_colour_gains: str = ""
    demo_image: str = ""             # 无摄像头时的演示图；留空用 public/demo/demo-leaf.jpg

    # --- 实时链路（Pi 端采集 + 分割推理 + 局域网推送）---
    live_enabled: bool = True
    live_model_path: str = ""        # 分割权重；.pt 走 ultralytics，.onnx 走 onnxruntime
    live_model_kind: str = "auto"    # auto / ultralytics / onnx / mock
    live_conf: float = 0.25          # 低于此值的实例直接丢
    live_iou: float = 0.45
    live_imgsz: int = 640
    live_stream_fps: int = 20        # 推给客户端的画面帧率上限
    live_infer_fps: float = 6.0      # 推理频率上限，Pi 5 上别开太高
    live_jpeg_quality: int = 78
    live_max_instances: int = 20
    live_token: str = ""             # 留空则不校验，局域网演示方便；对外网暴露前务必设置

    # --- 上传限制 ---
    max_upload_bytes: int = 8 * 1024 * 1024
    allowed_ext: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")
    allowed_mime: tuple[str, ...] = ("image/jpeg", "image/png", "image/webp")

    def __post_init__(self) -> None:
        if not self.dist_dir:
            object.__setattr__(self, "dist_dir", os.path.join(self.base_dir, "dist"))
        if not self.data_dir:
            object.__setattr__(self, "data_dir", os.path.join(self.base_dir, "data"))
        if not self.frontend_dir:
            object.__setattr__(self, "frontend_dir", self.base_dir)
        if not self.model_path:
            object.__setattr__(
                self, "model_path", os.path.join(self.base_dir, "backend", "models", "rice_cls.onnx")
            )
        if not self.live_model_path:
            object.__setattr__(
                self, "live_model_path", os.path.join(self.base_dir, "backend", "models", "rice_seg.onnx")
            )

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "daoan.db")

    @property
    def demo_image_path(self) -> str:
        """开发机上摄像头层没有硬件时用的演示图。

        `LIVE_DEMO_IMAGE` 可以指向任何一张图，方便没有摄像头时拿真实病叶特写验证推理。
        相对路径按项目根目录解析。
        """
        if self.demo_image:
            if os.path.isabs(self.demo_image):
                return self.demo_image
            return os.path.join(self.base_dir, self.demo_image)
        return os.path.join(self.base_dir, "public", "demo", "demo-leaf.jpg")

    @property
    def window_url(self) -> str:
        """窗口/浏览器要打开的地址。"""
        return f"http://127.0.0.1:{self.port}/"


def load_settings(**overrides) -> Settings:
    """从环境变量读配置，再用显式参数覆盖（命令行优先级最高）。"""
    values = {
        "host": os.getenv("HOST", "0.0.0.0"),
        "port": _env_int("PORT", 8000),
        "debug": _env_bool("DEBUG", False),
        "dev_server_port": _env_int("DEV_PORT", 5173),
        "confidence_threshold": float(os.getenv("CONFIDENCE_THRESHOLD", "0.60")),
        "vision_mode": os.getenv("VISION_MODE", "auto"),
        "auth_required": _env_bool("AUTH_REQUIRED", False),
        "auth_secret": os.getenv("AUTH_SECRET", "daoan-dev-secret-change-me"),
        "auth_ttl": _env_int("AUTH_TTL", 8 * 3600),
        "rate_limit_per_min": _env_int("RATE_LIMIT_PER_MIN", 120),
        "login_rate_limit_per_min": _env_int("LOGIN_RATE_LIMIT_PER_MIN", 10),
        "max_upload_bytes": _env_int("MAX_UPLOAD_MB", 8) * 1024 * 1024,
        "camera_mode": os.getenv("CAMERA_MODE", "auto"),
        "camera_index": _env_int("CAMERA_INDEX", 0),
        "camera_width": _env_int("CAMERA_WIDTH", 1920),
        "camera_height": _env_int("CAMERA_HEIGHT", 1080),
        "camera_bgr_swap": _env_bool("CAMERA_BGR_SWAP", False),
        "camera_awb": os.getenv("CAMERA_AWB", "auto"),
        "camera_colour_gains": os.getenv("CAMERA_COLOUR_GAINS", ""),
        # 云端模型：配了 KEY 才启用；MODEL 有默认值，通常只需填 KEY
        "llm_provider": os.getenv("LLM_PROVIDER", "qwen"),
        "llm_base_url": os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        "llm_api_key": os.getenv("LLM_API_KEY", ""),
        "llm_model": os.getenv("LLM_MODEL", "qwen-plus"),
        "llm_backup_provider": os.getenv("LLM_BACKUP_PROVIDER", "deepseek"),
        "llm_backup_base_url": os.getenv("LLM_BACKUP_BASE_URL", "https://api.deepseek.com/v1"),
        "llm_backup_api_key": os.getenv("LLM_BACKUP_API_KEY", ""),
        "llm_backup_model": os.getenv("LLM_BACKUP_MODEL", "deepseek-flash"),
        "llm_timeout": float(os.getenv("LLM_TIMEOUT", "8")),
        "vlm_base_url": os.getenv("VLM_BASE_URL", ""),
        "vlm_api_key": os.getenv("VLM_API_KEY", ""),
        "vlm_model": os.getenv("VLM_MODEL", "qwen3-vl-plus"),
        "review_low": float(os.getenv("REVIEW_LOW", "0.40")),
        "review_high": float(os.getenv("REVIEW_HIGH", "0.60")),
        "live_enabled": _env_bool("LIVE_ENABLED", True),
        "live_model_kind": os.getenv("LIVE_MODEL_KIND", "auto"),
        "live_conf": float(os.getenv("LIVE_CONF", "0.25")),
        "live_iou": float(os.getenv("LIVE_IOU", "0.45")),
        "live_imgsz": _env_int("LIVE_IMGSZ", 640),
        "live_stream_fps": _env_int("LIVE_STREAM_FPS", 20),
        "live_infer_fps": float(os.getenv("LIVE_INFER_FPS", "6")),
        "live_jpeg_quality": _env_int("LIVE_JPEG_QUALITY", 78),
        "live_max_instances": _env_int("LIVE_MAX_INSTANCES", 20),
        "live_token": os.getenv("LIVE_TOKEN", ""),
        "demo_image": os.getenv("LIVE_DEMO_IMAGE", ""),
    }
    live_model = os.getenv("LIVE_MODEL_PATH")
    if live_model:
        values["live_model_path"] = live_model
    model_path = os.getenv("MODEL_PATH")
    if model_path:
        values["model_path"] = model_path
    values.update({k: v for k, v in overrides.items() if v is not None})
    return Settings(**values)


# ---------------------------------------------------------------------------
# 兼容旧引用（scripts/start.sh、uvicorn backend.app:app、历史脚本）
# ---------------------------------------------------------------------------
_legacy = load_settings()

DIST_DIR = _legacy.dist_dir
HOST = _legacy.host
PORT = _legacy.port
DEBUG = _legacy.debug

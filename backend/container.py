"""依赖容器：把配置和四个后端模块装到一起。

整个程序只有 `build_container()` 一处知道「用哪个实现」，换模型、换检索、
换数据库都只动这里或环境变量，接口层与启动脚本不用改。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from .config import Settings, load_settings
from .services import (
    CameraService,
    ChainLLM,
    GuardService,
    KnowledgeService,
    NullLLM,
    QualityCheck,
    Store,
    VisionService,
    build_camera,
    build_knowledge,
    build_llm,
    build_vision,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Container:
    settings: Settings
    vision: VisionService
    camera: CameraService
    quality: QualityCheck
    knowledge: KnowledgeService
    llm: ChainLLM | NullLLM
    store: Store
    guard: GuardService

    def describe(self) -> dict:
        """给 /api/health 与启动日志用，说明当前跑的是真实组件还是降级实现。"""
        camera = self.camera.status()
        vision_name = getattr(self.vision, "name", type(self.vision).__name__)
        return {
            "vision": vision_name,
            "vision_note": "" if vision_name.startswith("onnx") else "未加载深度模型权重，使用颜色+形态基线",
            "camera": camera["backend"],
            "camera_count": len(camera["cameras"]),
            "quality": self.quality.name,
            "knowledge": getattr(self.knowledge, "name", type(self.knowledge).__name__),
            "llm": self.llm.describe(),
            "store": self.store.db_path,
            "confidence_threshold": self.guard.threshold,
            "auth_required": self.settings.auth_required,
        }


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or load_settings()
    container = Container(
        settings=settings,
        vision=build_vision(settings.model_path, settings.confidence_threshold, settings.vision_mode),
        camera=build_camera(
            settings.camera_mode,
            settings.camera_width,
            settings.camera_height,
            demo_path=settings.demo_image_path,
            bgr_swap=settings.camera_bgr_swap,
        ),
        quality=QualityCheck(),
        knowledge=build_knowledge(),
        llm=build_llm(settings),
        store=Store(settings.db_path),
        guard=GuardService(
            allowed_ext=settings.allowed_ext,
            allowed_mime=settings.allowed_mime,
            max_bytes=settings.max_upload_bytes,
            threshold=settings.confidence_threshold,
        ),
    )
    log.info("后端模块装配完成：%s", container.describe())
    return container

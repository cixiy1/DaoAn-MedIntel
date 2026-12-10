"""后端模块集合。

每个模块只暴露一个接口，装配在 `backend/container.py` 里完成：
    vision    视觉分类（ONNX 权重 / 基线分类器 / mock）
    camera    图像采集（picamera2 / rpicam 命令行 / 演示图）
    quality   画面质量与域外检测（模糊 / 过曝 / 非叶片）
    knowledge 知识检索与答案组织（词面检索 / 后续 FAISS）
    llm       云端模型（Qwen / DeepSeek 链式降级 + 灰区视觉复核）
    store     数据层（SQLite）
    guard     安全层（上传校验 / 元数据剥离 / 注入检测 / 拒识阈值）
    auth      应用安全（JWT 签发校验 / 口令 / 限流）
"""
from .auth import AuthPolicy, RateLimiter, TokenError, hash_password, sign_token, verify_password, verify_token
from .camera import CameraInfo, CameraService, CameraUnavailable, CaptureResult, build_camera
from .guard import GuardService, UploadVerdict
from .heuristic_vision import HeuristicVision
from .knowledge import Doc, KnowledgeService, LexicalKnowledge, build_knowledge
from .llm import ChainLLM, LLMReply, LLMUnavailable, NullLLM, Review, build_llm
from .llm_profile import LLMProfile, ProfileStore, mask_key
from .llm_runtime import LLMRuntime
from .quality import QualityCheck, QualityVerdict
from .store import Store
from .vision import MockVision, VisionResult, VisionService, build_vision

__all__ = [
    "AuthPolicy",
    "RateLimiter",
    "TokenError",
    "hash_password",
    "sign_token",
    "verify_password",
    "verify_token",
    "CameraInfo",
    "CameraService",
    "CameraUnavailable",
    "CaptureResult",
    "build_camera",
    "GuardService",
    "UploadVerdict",
    "HeuristicVision",
    "Doc",
    "KnowledgeService",
    "LexicalKnowledge",
    "build_knowledge",
    "ChainLLM",
    "LLMReply",
    "LLMUnavailable",
    "NullLLM",
    "Review",
    "build_llm",
    "LLMProfile",
    "ProfileStore",
    "mask_key",
    "LLMRuntime",
    "QualityCheck",
    "QualityVerdict",
    "Store",
    "MockVision",
    "VisionResult",
    "VisionService",
    "build_vision",
]

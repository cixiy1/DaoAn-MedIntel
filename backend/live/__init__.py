"""实时链路：采集 → 分割推理 → 局域网推送。

对外三个通道：
    /live/stream   MJPEG 画面，给客户端当「摄像头预览」
    /live/ws       WebSocket，推检测结果（JSON）
    /live/chat     SSE，接文本大模型做进一步解释

设计取舍：画面与结果分开推。画面要高帧率、可以丢；结果要准、可以慢。
混在一个通道里，弱网下必然要么画面卡、要么结果延迟。
"""
from __future__ import annotations

import logging

from ..config import Settings
from ..container import Container
from .camera_stream import build_stream
from .pipeline import LivePipeline
from .router import create_live_router
from .segmenter import build_segmenter

log = logging.getLogger(__name__)


# 按配置装配管线。硬件与模型都延迟到 start() 才真的打开——建应用时不该抢摄像头
def build_live(settings: Settings, container: Container) -> LivePipeline:
    def make_stream():
        return build_stream(
            settings.camera_mode,
            settings.camera_index,
            settings.camera_width,
            settings.camera_height,
            settings.demo_image_path,
            settings.camera_bgr_swap,
            settings.camera_awb,
            settings.camera_colour_gains,
        )

    def make_segmenter():
        return build_segmenter(
            settings.live_model_kind,
            settings.live_model_path,
            settings.live_conf,
            settings.live_iou,
            settings.live_imgsz,
        )

    return LivePipeline(
        make_stream,
        make_segmenter,
        jpeg_quality=settings.live_jpeg_quality,
        stream_fps=settings.live_stream_fps,
        infer_fps=settings.live_infer_fps,
        max_instances=settings.live_max_instances,
    )


__all__ = ["LivePipeline", "build_live", "create_live_router"]

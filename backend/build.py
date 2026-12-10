"""FastAPI 应用构建：路由 + CORS + 前端静态托管。

`create_app()` 只接收容器，因此应用本身无全局状态，测试里可以传假模块进去。

实时链路的摄像头与模型延迟到应用启动（lifespan）才打开：
命令行自检、单元测试、只跑接口的场景不该因为建了个 app 就去抢摄像头。
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .api import create_router
from .container import Container
from .live import build_live, create_live_router

log = logging.getLogger(__name__)


def create_app(container: Container) -> FastAPI:
    settings = container.settings
    live = build_live(settings, container) if settings.live_enabled else None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if live is not None:
            live.start()
        try:
            yield
        finally:
            if live is not None:
                live.stop()

    app = FastAPI(
        title="稻安智医 · DaoAn MedIntel",
        version="0.3.0",
        description="实时分割诊断 + 农业问答 + 三层安全防护",
        lifespan=lifespan,
    )

    # 开发态前端由 vite 直连（5173），生产态同源，两种都放行本机来源。
    # Flutter web 从手机浏览器打开时来源是 http://<局域网IP>:5173，仅放行本机不够，
    # 所以再按正则放行三段私网地址（10/8、192.168/16、172.16/12），公网来源仍拦。
    # 原生客户端（Android/iOS）不是浏览器，不受 CORS 约束。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost:{settings.dev_server_port}",
            f"http://127.0.0.1:{settings.dev_server_port}",
            f"http://localhost:{settings.port}",
            f"http://127.0.0.1:{settings.port}",
        ],
        allow_origin_regex=(
            r"^https?://("
            r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            r"|192\.168\.\d{1,3}\.\d{1,3}"
            r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
            r")(:\d{1,5})?$"
        ),
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
        # 摄像头拍照接口把相机信息放在响应头里，跨源时前端要能读到
        expose_headers=[
            "X-Camera-Index",
            "X-Camera-Backend",
            "X-Camera-Synthetic",
            "X-Camera-Width",
            "X-Camera-Height",
            "X-Camera-Elapsed-Ms",
        ],
    )

    app.include_router(create_router(container))
    if live is not None:
        app.include_router(create_live_router(container, live))
    app.state.live = live

    _mount_frontend(app, settings.dist_dir)
    return app


def _mount_frontend(app: FastAPI, dist_dir: str) -> None:
    """托管 dist/，深链回退 index.html。必须在业务路由之后注册。"""
    dist_abs = os.path.abspath(dist_dir)
    index_file = os.path.join(dist_abs, "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        candidate = os.path.normpath(os.path.join(dist_abs, full_path))
        if full_path and candidate.startswith(dist_abs) and os.path.isfile(candidate):
            return FileResponse(candidate)
        if os.path.isfile(index_file):
            return FileResponse(index_file)
        return JSONResponse(
            status_code=404,
            content={
                "detail": "前端未构建：请在开发机执行 `pnpm build` 生成 dist/，或改用 `python main.py --dev`。",
                "dist_dir": dist_abs,
            },
        )

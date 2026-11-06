"""FastAPI 应用构建：路由 + CORS + 前端静态托管。

`create_app()` 只接收容器，因此应用本身无全局状态，测试里可以传假模块进去。
"""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .api import create_router
from .container import Container

log = logging.getLogger(__name__)


def create_app(container: Container) -> FastAPI:
    settings = container.settings
    app = FastAPI(
        title="稻安智医 · DaoAn MedIntel",
        version="0.2.0",
        description="图像诊断 + 农业问答 + 三层安全防护",
    )

    # 开发态前端由 vite 直连（5173），生产态同源，两种都放行本机来源
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost:{settings.dev_server_port}",
            f"http://127.0.0.1:{settings.dev_server_port}",
            f"http://localhost:{settings.port}",
            f"http://127.0.0.1:{settings.port}",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
        # 摄像头拍照接口把相机信息放在响应头里，跨源时前端要能读到
        expose_headers=["X-Camera-Index", "X-Camera-Backend", "X-Camera-Synthetic", "X-Camera-Width", "X-Camera-Height", "X-Camera-Elapsed-Ms"],
    )

    app.include_router(create_router(container))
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

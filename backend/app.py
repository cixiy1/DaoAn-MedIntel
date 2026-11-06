"""兼容入口。

新入口在根目录 `main.py`（起窗口 + 起前端 + 装配后端）。
本文件保留旧启动方式：`uvicorn backend.app:app`、`python -m backend.app`。
"""
from __future__ import annotations

from .build import create_app
from .config import DEBUG, HOST, PORT
from .container import Container, build_container

_container: Container = build_container()
app = create_app(_container)


def get_container() -> Container:
    return _container


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)

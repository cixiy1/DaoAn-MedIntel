"""稻安智医后端配置。

开发机（Apple Silicon arm64 macOS）与树莓派（arm64 Linux）架构一致，
本配置可直接在两环境复用：后端既提供 /api/* 接口，也托管前端 dist/ 静态产物。
"""
import os

# 项目根目录（backend/ 的父目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 前端构建产物目录（由 `pnpm build` 生成）。Pi 上只需该目录，无需 Node。
DIST_DIR = os.path.join(BASE_DIR, "dist")

# 监听地址与端口。Pi 上常用 0.0.0.0 以允许局域网访问。
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

# 是否启用调试（仅本机开发时用，Pi 上保持 False）
DEBUG = os.getenv("DEBUG", "false").lower() in ("1", "true", "yes")

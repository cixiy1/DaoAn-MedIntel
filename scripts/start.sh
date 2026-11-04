#!/usr/bin/env bash
# 稻安智医启动脚本：创建虚拟环境、安装依赖，并拉起 FastAPI 后端。
# 后端会同时托管前端 dist/ 与 /api/*，因此“启动后端即拉起前端”。
#
# 用法：
#   ./scripts/start.sh            # 默认 0.0.0.0:8000
#   HOST=127.0.0.1 PORT=8080 ./scripts/start.sh
#
# 适用于 Apple Silicon macOS 与树莓派（arm64）同架构环境。
set -euo pipefail

# 切到项目根目录（脚本位于 <root>/scripts/）
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VENV="${VENV_DIR:-$ROOT/.venv}"

if [ ! -d "$VENV" ]; then
  echo "[start] 创建虚拟环境 $VENV"
  python3 -m venv "$VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "[start] 安装后端依赖"
pip install -q -r backend/requirements.txt

echo "[start] 拉起后端（托管前端 + /api），监听 ${HOST:-0.0.0.0}:${PORT:-8000}"
exec uvicorn backend.app:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" ${DEBUG:+"--reload"}

#!/usr/bin/env bash
# 稻安智医启动脚本：创建虚拟环境、安装依赖，再由 main.py 装配模块并拉起服务。
# 前端 dist/ 与 /api/* 由同一个进程提供——“启动后端即拉起前端”。
#
# 用法：
#   ./scripts/start.sh                 # 有桌面就开窗口，无桌面自动 --no-window
#   HEADLESS=1 ./scripts/start.sh      # 强制无界面（systemd / SSH / 服务器）
#   HOST=127.0.0.1 PORT=8080 ./scripts/start.sh
#
# 树莓派首次使用先装系统库（窗口的 GTK 后端 + CSI 摄像头栈）：
#   sudo apt install python3-gi gir1.2-webkit2-4.1 python3-picamera2 rpicam-apps
#   sudo usermod -aG video $USER   # 摄像头访问权限，重新登录生效
# 摄像头没装/没接好不会影响启动，只是「摄像头拍照」标签显示不可用。
set -euo pipefail

# 切到项目根目录（脚本位于 <root>/scripts/）
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VENV="${VENV_DIR:-$ROOT/.venv}"

# venv 必须能看见系统装的 PyGObject(gi)，否则 Linux 上开不了原生窗口。
if [ ! -d "$VENV" ]; then
  echo "[start] 创建虚拟环境 $VENV（--system-site-packages）"
  python3 -m venv --system-site-packages "$VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

if ! python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"; then
  echo "[start] 需要 Python 3.11+，当前：$(python -V 2>&1)" >&2
  exit 1
fi

echo "[start] 安装后端依赖"
pip install -q -r backend/requirements.txt

# 无图形环境（systemd 启动时就是）必须 --no-window，否则 pywebview 初始化会失败
ARGS=(--host "${HOST:-0.0.0.0}" --port "${PORT:-8000}")
if [ "${HEADLESS:-0}" = "1" ] || { [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; }; then
  echo "[start] 无图形环境，按无界面模式启动"
  ARGS+=(--no-window)
else
  echo "[start] 检测到图形环境，启动窗口"
fi
[ "${DEBUG:-0}" = "1" ] && ARGS+=(--debug)

echo "[start] 启动服务，监听 ${HOST:-0.0.0.0}:${PORT:-8000}"
exec python main.py "${ARGS[@]}"

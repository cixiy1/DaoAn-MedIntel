#!/usr/bin/env bash
# 桌面图标入口：点一下打开稻安智医窗口。
#
# 两种情形：
#   1. 服务没在跑 → 起完整程序（后端 + 原生窗口）
#   2. 服务已在跑（systemd 常驻，或上次没关）→ 只开窗口接上去
# 这样重复点击不会起第二份后端，也不会撞 8000 端口。
set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

LOG_DIR="$APP_DIR/data"
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/desktop.log"

PY="$APP_DIR/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"

# 没有终端（Terminal=false），出错只能靠通知和日志，但两者缺失也不能卡住启动
say() {
  printf '%s  %s\n' "$(date '+%F %T')" "$*" >>"$LOG"
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -i "$APP_DIR/deploy/daoan-medintel.png" "稻安智医" "$*" 2>/dev/null || true
  fi
}

if [ ! -f "$APP_DIR/dist/index.html" ]; then
  say "前端未构建：缺 dist/index.html，请先在开发机执行 pnpm build 并同步"
  exit 1
fi

if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
  say "虚拟环境不存在：请先执行 scripts/start.sh 安装依赖"
  exit 1
fi

printf '\n===== %s 点击桌面图标 =====\n' "$(date '+%F %T')" >>"$LOG"

# 服务已经在跑（systemd 常驻，或上次没关）就只开窗口，避免撞 8000 端口。
# 判定不能只看端口通不通，还要确认对面确实是本程序。
if "$PY" - <<'EOF'
import json, sys, urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=1.5) as resp:
        ok = json.load(resp).get("status") == "ok"
except Exception:
    ok = False
sys.exit(0 if ok else 1)
EOF
then
  "$PY" main.py --attach >>"$LOG" 2>&1
  exit $?
fi

# 单实例锁：没有常驻服务时，防止连点两下起两份后端
exec 9>"$LOG_DIR/.desktop.lock"
if ! flock -n 9; then
  "$PY" main.py --attach >>"$LOG" 2>&1
  exit $?
fi

"$PY" main.py >>"$LOG" 2>&1
RC=$?
if [ "$RC" -ne 0 ]; then
  say "启动失败（退出码 $RC），详见 data/desktop.log"
fi
exit "$RC"

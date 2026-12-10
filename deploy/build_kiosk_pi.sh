#!/usr/bin/env bash
# 在树莓派（Debian 12 / arm64）本机构建 Flutter 展示端。
#
# 前置条件：
#   - 项目已同步到 /home/xwj/DaoAn-MedIntel
#   - sudo apt install clang cmake ninja-build pkg-config libgtk-3-dev \
#       liblzma-dev libstdc++-12-dev libglu1-mesa xz-utils unzip zip \
#       fonts-noto-cjk fonts-wqy-zenhei
#   - sudo locale-gen zh_CN.UTF-8
#
# Flutter 官方不提供 arm64 Linux SDK，这里用清华镜像克隆框架源码，
# 首次运行 flutter 时会自动从国内镜像下载 arm64 Dart SDK 与 Linux engine。
set -euo pipefail

APP_DIR="/home/xwj/DaoAn-MedIntel/mobile"
SDK_DIR="$HOME/flutter"
FLUTTER_VER="3.47.7"

export PUB_HOSTED_URL="https://pub.flutter-io.cn"
export FLUTTER_STORAGE_BASE_URL="https://storage.flutter-io.cn"
export FLUTTER_GIT_URL="https://mirrors.tuna.tsinghua.edu.cn/git/flutter-sdk.git"

# ① 装 SDK（已装则跳过）
if [ ! -x "$SDK_DIR/bin/flutter" ]; then
  git clone --depth 1 -b "$FLUTTER_VER" \
    https://mirrors.tuna.tsinghua.edu.cn/git/flutter-sdk.git "$SDK_DIR"
  git config --global --add safe.directory "$SDK_DIR"
fi
export PATH="$SDK_DIR/bin:$PATH"

# ② 拉 Linux 桌面 engine（已缓存则秒过）
flutter precache --linux

# ③ 构建。API 地址指向本机后端；汉字字体由主题里的 Noto Sans CJK SC 指定。
cd "$APP_DIR"
flutter pub get
flutter build linux --release --dart-define=API_BASE_URL=http://127.0.0.1:8000

BUNDLE="$APP_DIR/build/linux/arm64/release/bundle"
echo "构建完成：$BUNDLE/daoan_live"

# ④ 安装自启服务
sudo cp "$APP_DIR/../deploy/daoan-kiosk-app.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now daoan-kiosk-app

echo "开机自启已启用：systemctl status daoan-kiosk-app"

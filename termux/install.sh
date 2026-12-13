#!/data/data/com.termux/files/usr/bin/bash
# Termux 环境安装脚本（APK 构建失败或需要 OCR 时的回退方案）。
#
# 前置：
#   - 已从 F-Droid 安装 Termux（勿用 Google Play 版，版本过旧）
#   - 若要图形界面，另需 Termux:X11 应用（推荐）或 VNC 方案（见 README）
#
# 用法：
#   bash termux/install.sh
set -e

echo "==> 1/5 更新包索引"
pkg update -y && pkg upgrade -y

echo "==> 2/5 安装基础依赖"
pkg install -y python python-pip git clang make pkg-config
pkg install -y libjpeg-turbo libpng freetype libffi openssl zlib

echo "==> 3/5 安装 SDL2（Kivy 图形后端，来自 x11-repo）"
pkg install -y x11-repo || true
pkg install -y sdl2 sdl2-image sdl2-mixer sdl2-ttf || true

echo "==> 4/5 安装 Python 依赖（Kivy / Pillow / numpy / pytesseract）"
pip install --upgrade pip
pip install "kivy>=2.2.0" "Pillow>=9.0.0" "numpy>=1.21.0" "pytesseract>=0.3.10"

echo "==> 5/5 安装离线 OCR 引擎（Tesseract + 中文语言包）"
pkg install -y tesseract tesseract-lang || true

echo ""
echo "安装完成。运行： bash termux/run.sh"
echo "如提示缺少图形显示，请先启动 Termux:X11 或 VNC，见 README「Termux 运行方式」。"

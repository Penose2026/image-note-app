#!/data/data/com.termux/files/usr/bin/bash
# Termux 启动脚本。
#
# 图形显示二选一：
#   A) Termux:X11（推荐，真·安卓窗口）
#      1. 安装 Termux:X11 应用并打开
#      2. 运行本脚本
#   B) VNC（兼容性更好）
#      pkg install -y tigervnc xfce4
#      vncserver -localhost :1   然后在 VNC 客户端里打开 127.0.0.1:5901
#      export DISPLAY=:1
#
# 用法：
#   bash termux/run.sh
set -e

cd "$(dirname "$0")/.."
echo "工作目录：$(pwd)"

# Termux 下数据目录（若已用 APK，二者目录不同，见 README「数据目录与备份」）
export IMAGENOTES_DATA_DIR="${IMAGENOTES_DATA_DIR:-$HOME/.local/share}"

# Tesseract 语言包路径（Termux 默认安装位置）
export TESSDATA_PREFIX="${TESSDATA_PREFIX:-$PREFIX/share/tesseract/tessdata}"

# Kivy 图形后端
export KIVY_WINDOW="${KIVY_WINDOW:-sdl2}"
export KIVY_GL_BACKEND="${KIVY_GL_BACKEND:-sdl2}"

# Termux:X11 下 DISPLAY 通常为 :0
export DISPLAY="${DISPLAY:-:0}"

echo "DISPLAY=$DISPLAY  OCR=tesseract  数据目录=$IMAGENOTES_DATA_DIR"
python main.py

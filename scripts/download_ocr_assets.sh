#!/usr/bin/env bash
# 可选：下载离线 OCR 资源。
# 说明：本项目默认不在 APK 内打包重型 OCR 引擎。Tesseract 语言包在 Termux 下通过
#      `pkg install tesseract tesseract-lang` 安装即可，无需脚本。
# 本脚本仅用于：在桌面临时获取中文语言包 / 可选中文字体，便于本地调试。
set -euo pipefail

ASSETS_DIR="$(cd "$(dirname "$0")/.." && pwd)/assets/ocr_assets"
mkdir -p "$ASSETS_DIR"
echo "OCR 资源目录：$ASSETS_DIR"

echo "提示："
echo "  1) Termux 离线 OCR： pkg install tesseract tesseract-lang"
echo "  2) 桌面离线 OCR：    sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim"
echo "  3) 如需自定义语言包，将 *.traineddata 放入上面目录，并设置环境变量"
echo "     TESSDATA_PREFIX 指向该目录。"
echo ""
echo "中文字体（可选，用于修复中文显示）："
echo "  将任意支持中文的 .ttf/.otf 放入 assets/fonts/ 即可被自动加载。"

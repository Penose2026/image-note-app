#!/usr/bin/env bash
# 本地打包成可上传 GitHub 的 zip。
# 用法： bash scripts/package_zip.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

OUT_NAME="image-note-app.zip"
OUT_PATH="$(cd "$ROOT/.." && pwd)/$OUT_NAME"

# 排除运行时数据、构建产物、虚拟环境、密钥等
zip -r "$OUT_PATH" . \
  -x "*/__pycache__/*" \
  -x "*.pyc" \
  -x ".buildozer/*" \
  -x "bin/*" \
  -x ".git/*" \
  -x ".venv/*" \
  -x "venv/*" \
  -x "data/*" \
  -x "*.db" \
  -x "*.keystore" \
  -x "*.jks" \
  -x ".uploads/*" \
  -x ".DS_Store"

echo "已生成：$OUT_PATH"

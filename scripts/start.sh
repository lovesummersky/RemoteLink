#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[错误] 未找到 python3，请先安装 Python 3.9+。"
  exit 1
fi
exec "$PYTHON" bootstrap.py "$@"

#!/usr/bin/env bash
# 苗程 VetSchedule 一键启动：准备 Python 环境与前端构建，然后单进程启动 FastAPI
# （API + 托管 frontend/dist）。启动后访问 http://127.0.0.1:8000
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PY=python3
if [ ! -d .venv ]; then
  echo "[start] 创建 Python 虚拟环境 .venv ..."
  "$PY" -m venv .venv
fi
echo "[start] 安装/校验后端依赖 ..."
.venv/bin/pip install -q -r backend/requirements.txt

if [ ! -d frontend/node_modules ]; then
  echo "[start] 安装前端依赖 ..."
  (cd frontend && npm install --no-audit --no-fund)
fi
if [ ! -f frontend/dist/index.html ]; then
  echo "[start] 构建前端 ..."
  (cd frontend && npm run build)
fi

echo "[start] 启动服务： http://127.0.0.1:8000 （Ctrl+C 停止）"
exec .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

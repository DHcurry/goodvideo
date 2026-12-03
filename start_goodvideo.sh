#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$ROOT_DIR/.venv/bin" ]; then
  export PATH="$ROOT_DIR/.venv/bin:$PATH"
fi

cd "$ROOT_DIR"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[GoodVideo] 已创建 .env，请在页面「设置」或 .env 中填入 MiniMax / DashScope API Key。"
fi

UVICORN_BIN="${ROOT_DIR}/.venv/bin/uvicorn"
if [ ! -x "$UVICORN_BIN" ]; then
  UVICORN_BIN="uvicorn"
fi

echo "[GoodVideo] 启动后端 FastAPI (http://127.0.0.1:17177)..."
"$UVICORN_BIN" src.apps.comic_gen.api:app --host 127.0.0.1 --port 17177 &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "[GoodVideo] 正在关闭前后端服务..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[GoodVideo] 启动前端带货节点画布工作台 (http://localhost:3008/#/ecommerce)..."
cd "$ROOT_DIR/frontend"
npm run dev

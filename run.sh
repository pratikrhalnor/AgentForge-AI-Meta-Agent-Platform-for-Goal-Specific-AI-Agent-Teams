#!/usr/bin/env bash
# Starts the FastAPI backend (:8000) and the Next.js frontend (:3000). Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-dev}"   # dev | prod

( cd backend && . .venv/bin/activate && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 ) &
API=$!
trap 'kill $API $WEB 2>/dev/null || true' EXIT INT TERM

cd frontend
if [ "$MODE" = "prod" ]; then
  npm run build && npm run start -- -p 3000 &
else
  npm run dev -- -p 3000 &
fi
WEB=$!
echo "AgentForge:  http://localhost:3000   (API docs: http://localhost:8000/docs)"
wait

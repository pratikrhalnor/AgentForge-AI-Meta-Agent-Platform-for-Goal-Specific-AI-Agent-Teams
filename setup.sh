#!/usr/bin/env bash
# One-time setup for Ubuntu: backend venv + frontend dependencies.
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Backend (Python venv)"
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
python -m app.cli build-synthetic
cd ..

echo "==> Frontend (npm)"
cd frontend
npm install --no-audit --no-fund
[ -f .env.local ] || echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
cd ..

echo
echo "Done. Add a free key to backend/.env (GROQ_API_KEY or GEMINI_API_KEY), or paste it in the app's Settings page."
echo "Start everything with: ./run.sh"

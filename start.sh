#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "=== MedNex OPD Triage Prototype Launcher ==="

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

if [ ! -f "models/triage_model.joblib" ] || [ ! -f "models/dept_model.joblib" ]; then
  echo "Models not found in models/. Generating 30,000 synthetic demo records and training baseline pipeline..."
  python3 -m ml.train
fi

echo "Starting FastAPI backend on http://127.0.0.1:8000 ..."
python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "Shutting down MedNex services..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "Starting React + Vite frontend on http://127.0.0.1:5173 ..."
cd frontend
if [ ! -d "node_modules" ]; then
  npm install
fi
npm run dev -- --host 127.0.0.1 --port 5173

@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"
echo === MedNex OPD Triage Prototype Launcher ===

if not exist ".env" (
  if exist ".env.example" (
    copy ".env.example" ".env" >nul
    echo Created .env from .env.example
  )
)

if not exist "models\triage_model.joblib" (
  echo Models not found. Generating 30,000 synthetic demo records and training pipeline...
  python -m ml.train
)

echo Starting FastAPI backend on http://127.0.0.1:8000 ...
start "MedNex Backend" cmd /k "python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload"

echo Starting React + Vite frontend on http://127.0.0.1:5173 ...
cd frontend
if not exist "node_modules" (
  call npm install
)
call npm run dev -- --host 127.0.0.1 --port 5173

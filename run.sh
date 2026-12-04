#!/bin/bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

# Stop any previous instance of this app
echo "[setup] stopping any previous servers..."
lsof -ti:8000 -ti:8001 -ti:8002 -ti:5173 2>/dev/null | xargs -r kill 2>/dev/null
sleep 1

# Backend venv
if [ ! -f ".venv/bin/python" ]; then
  echo "[setup] creating Python venv..."
  python3 -m venv .venv
fi

echo "[setup] installing Python deps..."
.venv/bin/pip install -q "fastapi==0.115.6" "uvicorn[standard]" pyyaml pydantic anthropic pytest

# Frontend deps
if [ ! -d "frontend/node_modules" ]; then
  echo "[setup] installing frontend deps..."
  cd frontend && npm install && cd "$ROOT"
fi

# R17: two backend instances + nginx load balancer (if nginx available)
if command -v nginx >/dev/null 2>&1; then
  echo "[start] backend instances on http://localhost:8001 and :8002"
  .venv/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port 8001 &
  BACKEND1_PID=$!
  .venv/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port 8002 &
  BACKEND2_PID=$!

  echo "[start] nginx load balancer on http://localhost:8000"
  nginx -c "$ROOT/nginx/nginx.conf"
else
  echo "[start] nginx not found, falling back to single backend on http://localhost:8000"
  .venv/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 &
  BACKEND1_PID=$!
  BACKEND2_PID=""
fi

# Start frontend
echo "[start] frontend on http://localhost:5173"
cd frontend && npm run dev -- --host &
FRONTEND_PID=$!
cd "$ROOT"

echo ""
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo ""
echo "Press Ctrl+C to stop both servers."

trap '
  kill "$FRONTEND_PID" "$BACKEND1_PID" "$BACKEND2_PID" 2>/dev/null
  nginx -s stop 2>/dev/null
  echo "Stopped."
' INT TERM
wait

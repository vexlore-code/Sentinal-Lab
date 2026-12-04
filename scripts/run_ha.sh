#!/usr/bin/env bash
# R17 High-Availability Local Launcher:
# Starts 2 independent FastAPI instances (8001, 8002), standalone Outbox Worker,
# and optionally nginx LB on 8080 (stack/lb/nginx.conf).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON="${ROOT_DIR}/.venv/bin/python"
UVICORN="${ROOT_DIR}/.venv/bin/uvicorn"
export DB_PATH="${DB_PATH:-${ROOT_DIR}/data/cha_bagan_ops.db}"
mkdir -p "$(dirname "$DB_PATH")"

echo "Starting CHA-BAGAN OPS AI HA stack (shared DB: $DB_PATH)..."

INSTANCE_ID=api-1 "$UVICORN" src.api.app:app --host 0.0.0.0 --port 8001 &
PID1=$!
INSTANCE_ID=api-2 "$UVICORN" src.api.app:app --host 0.0.0.0 --port 8002 &
PID2=$!
WORKER_ID=worker-1 "$PYTHON" -m src.worker.runner --db "$DB_PATH" --interval 1.0 &
PIDW=$!

cleanup() {
  echo "Stopping HA stack..."
  kill "$PID1" "$PID2" "$PIDW" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || echo '127.0.0.1')"
echo "  Local UI & API 1:   http://localhost:8001"
echo "  Same-Network (LAN): http://${LAN_IP}:8001"
echo "  API Instance 2:     http://${LAN_IP}:8002/healthz"
echo "  Outbox Worker:      PID $PIDW"
echo "  To put Nginx LB on :8080:"
echo "    docker run --rm -p 8080:8080 -v \"$ROOT_DIR/stack/lb/nginx.conf:/etc/nginx/nginx.conf:ro\" --add-host=host.docker.internal:host-gateway nginx:1.27.2-alpine"
wait

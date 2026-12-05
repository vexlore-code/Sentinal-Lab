#!/usr/bin/env bash
set -euo pipefail

SENTINAL_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$SENTINAL_ROOT"
SENTINAL_USE_NGINX=true
SENTINAL_DEMO_GITOPS=false
SENTINAL_FULL=false
SENTINAL_MODEL=''
while (($#)); do
  case "$1" in
    --single) SENTINAL_USE_NGINX=false ;;
    --demo-gitops) SENTINAL_DEMO_GITOPS=true ;;
    --full) SENTINAL_FULL=true; SENTINAL_DEMO_GITOPS=true ;;
    --model) shift; SENTINAL_MODEL="${1:?Supply an installed Ollama model}" ;;
    *) printf 'Usage: bash run.sh [--single] [--full|--demo-gitops] [--model installed-model]\n' >&2; exit 2 ;;
  esac
  shift
done
if ! command -v nginx >/dev/null 2>&1; then SENTINAL_USE_NGINX=false; fi
SENTINAL_PORTS=(8000 5173)
if "$SENTINAL_USE_NGINX"; then
  SENTINAL_PORTS+=(8001 8002)
fi
# Refuse collisions instead of stopping unrelated development services.
python3 - "${SENTINAL_PORTS[@]}" <<'PY'
import socket
import sys
for port in sys.argv[1:]:
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(('127.0.0.1', int(port)))
        except OSError:
            raise SystemExit(f'Port {port} is occupied. Stop your old project server before running this launcher.')
PY

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r requirements.txt
if "$SENTINAL_FULL"; then
  if ! "$SENTINAL_USE_NGINX"; then
    printf 'Full profile requires local nginx for two API instances.\n' >&2
    exit 1
  fi
  docker compose -f ops/telemetry/compose.yaml up -d
  export OTEL_EXPORTER_OTLP_ENDPOINT="${OTEL_EXPORTER_OTLP_ENDPOINT:-http://127.0.0.1:14318}"
fi
if "$SENTINAL_DEMO_GITOPS" || [[ -n "$SENTINAL_MODEL" ]]; then
  SENTINAL_SETUP_ARGS=()
  if [[ -n "$SENTINAL_MODEL" ]]; then SENTINAL_SETUP_ARGS+=(--model "$SENTINAL_MODEL"); fi
  SENTINAL_RECOVERY_CONFIG="$(.venv/bin/python -m backend.demo_setup "${SENTINAL_SETUP_ARGS[@]}")"
  export SENTINAL_RECOVERY_CONFIG
fi
if [[ ! -d frontend/node_modules ]]; then
  npm --prefix frontend ci
fi

SENTINAL_PIDS=()
cleanup() {
  trap - EXIT INT TERM
  if ((${#SENTINAL_PIDS[@]})); then
    kill "${SENTINAL_PIDS[@]}" 2>/dev/null || true
    wait "${SENTINAL_PIDS[@]}" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

.venv/bin/python -m backend.worker &
SENTINAL_PIDS+=("$!")
if "$SENTINAL_USE_NGINX"; then
  .venv/bin/python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8001 &
  SENTINAL_PIDS+=("$!")
  .venv/bin/python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8002 &
  SENTINAL_PIDS+=("$!")
  mkdir -p "$SENTINAL_ROOT/backend/data/nginx"
  nginx -p "$SENTINAL_ROOT/backend/data/nginx/" -c "$SENTINAL_ROOT/nginx/nginx.conf" -g 'daemon off;' &
  SENTINAL_PIDS+=("$!")
else
  .venv/bin/python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 &
  SENTINAL_PIDS+=("$!")
fi
node frontend/node_modules/vite/bin/vite.js --host 0.0.0.0 --port 5173 --strictPort --config frontend/vite.config.js frontend &
SENTINAL_PIDS+=("$!")
printf '\nDashboard: http://localhost:5173\nAPI: http://localhost:8000/docs\nReadiness: http://localhost:8000/ready\nCtrl+C stops only the processes started by this launcher.\n'
# A failed API instance must not tear down its healthy peer or the dashboard.
wait "${SENTINAL_PIDS[@]}"

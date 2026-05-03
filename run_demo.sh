#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8001}"
UI_PORT="${UI_PORT:-8080}"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
UI_HOST="${UI_HOST:-127.0.0.1}"

BACKEND_PID=""
UI_PID=""

cleanup() {
  echo
  echo "Stopping lab automation demo..."
  if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
    kill "${BACKEND_PID}" 2>/dev/null || true
  fi
  if [[ -n "${UI_PID}" ]] && kill -0 "${UI_PID}" 2>/dev/null; then
    kill "${UI_PID}" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

wait_for_url() {
  local url="$1"
  local label="$2"
  for _ in {1..40}; do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "${label} is ready: ${url}"
      return 0
    fi
    sleep 0.25
  done
  echo "${label} did not become ready: ${url}" >&2
  return 1
}

ensure_port_free() {
  local host="$1"
  local port="$2"
  local label="$3"
  if ! "${ROOT_DIR}/.venv/bin/python" - "$host" "$port" <<'PY'
import socket
import sys

host, port = sys.argv[1], int(sys.argv[2])
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    sock.bind((host, port))
except OSError:
    sys.exit(1)
finally:
    sock.close()
PY
  then
    echo "${label} port is already in use: ${host}:${port}" >&2
    echo "Stop the existing process or choose another port, for example:" >&2
    echo "  ${label^^}_PORT=$((port + 1)) ./run_demo.sh" >&2
    exit 1
  fi
}

need_cmd curl

cd "${ROOT_DIR}"

if [[ ! -x ".venv/bin/python" ]]; then
  echo "Creating Python virtual environment..."
  need_cmd python3
  python3 -m venv .venv
fi

if [[ ! -f ".env" ]]; then
  echo "No .env found. Create one from .env.example and add OPENAI_API_KEY."
  echo "Continuing anyway; manual transfers will work, agent runs may fail."
elif ! grep -q '^OPENAI_API_KEY=' ".env"; then
  echo ".env exists, but OPENAI_API_KEY is missing. Agent runs may fail."
fi

echo "Installing/updating Python dependencies..."
".venv/bin/python" -m pip install -r requirements.txt

echo "Preparing WASM UI bundle..."
cd "${ROOT_DIR}/pipette-wasm-ui"
if command -v wasm-pack >/dev/null 2>&1; then
  if ! wasm-pack build --target web --out-dir www/pkg; then
    echo "WASM rebuild failed; using existing www/pkg bundle if present."
  fi
else
  echo "wasm-pack not found; using existing www/pkg bundle."
fi

if [[ ! -f "www/pkg/pipette_wasm_ui.js" ]]; then
  echo "Missing WASM bundle at pipette-wasm-ui/www/pkg/pipette_wasm_ui.js" >&2
  echo "Install wasm-pack and rerun this script." >&2
  exit 1
fi

ensure_port_free "${BACKEND_HOST}" "${BACKEND_PORT}" "backend"
ensure_port_free "${UI_HOST}" "${UI_PORT}" "ui"

echo "Starting backend on http://${BACKEND_HOST}:${BACKEND_PORT}"
cd "${ROOT_DIR}"
".venv/bin/uvicorn" backend:app --host "${BACKEND_HOST}" --port "${BACKEND_PORT}" &
BACKEND_PID="$!"

echo "Starting UI on http://${UI_HOST}:${UI_PORT}"
cd "${ROOT_DIR}/pipette-wasm-ui/www"
"${ROOT_DIR}/.venv/bin/python" -m http.server "${UI_PORT}" --bind "${UI_HOST}" &
UI_PID="$!"

wait_for_url "http://${BACKEND_HOST}:${BACKEND_PORT}/status" "Backend"
wait_for_url "http://${UI_HOST}:${UI_PORT}/" "UI"

echo
echo "Lab automation demo is running."
echo "UI:      http://${UI_HOST}:${UI_PORT}/"
echo "Backend: http://${BACKEND_HOST}:${BACKEND_PORT}/status"
echo "Runs:    http://${BACKEND_HOST}:${BACKEND_PORT}/runs"
echo
echo "Press Ctrl+C to stop both servers."

wait

#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  echo "Missing .venv. Run ./scripts/setup.sh first."
  exit 1
fi

export PYTHONPATH="$ROOT/src"
# Always loopback — this app holds personal chat history.
HOST="${AGENT_HOST:-127.0.0.1}"
PORT="${AGENT_PORT:-8000}"

echo "API  http://${HOST}:${PORT}"
echo "UI   http://127.0.0.1:5173"
echo

./.venv/bin/uvicorn agent.api.app:app --host "$HOST" --port "$PORT" --reload --reload-dir src &
API_PID=$!
cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$ROOT/apps/web"
npm run dev

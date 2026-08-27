#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v python3.12 >/dev/null 2>&1; then
  echo "Installing Python 3.12 with Homebrew…"
  brew install python@3.12
fi

python3.12 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -e ".[dev]"

if [[ ! -f .env ]]; then
  cp .env.example .env
fi

mkdir -p data/sqlite data/vault data/workspace data/cache data/lancedb
chmod 700 data

cd "$ROOT/apps/web"
npm install

cat <<'EOF'

Personal Agent is installed.

  brew install ollama
  ollama serve
  ollama pull qwen3:4b
  ollama pull nomic-embed-text
  ./scripts/dev.sh

Open http://127.0.0.1:5173

Coding sandbox: data/workspace
Documents:      data/vault
EOF

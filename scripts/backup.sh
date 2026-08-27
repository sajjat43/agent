#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$HOME/AgentBackups"
mkdir -p "$DEST"
chmod 700 "$DEST"
tar -C "$ROOT" -czf "$DEST/agent-$STAMP.tgz" data
chmod 600 "$DEST/agent-$STAMP.tgz"
echo "Wrote $DEST/agent-$STAMP.tgz"

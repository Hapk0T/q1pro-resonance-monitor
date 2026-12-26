#!/usr/bin/env bash
set -euo pipefail
RAW="https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "$RAW/install.py" -o "$TMP/install.py"
curl -fsSL "$RAW/resonance_monitor.py" -o "$TMP/resonance_monitor.py"
exec python3 "$TMP/install.py" --dir "${Q1PR_DIR:-$HOME/.local/share/q1pro-resonance-monitor}" "$@"

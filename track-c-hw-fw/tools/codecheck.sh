#!/usr/bin/env bash
# Deterministic static analysis gate for host firmware code (fw-common + fw-app).
# Rules: ../codechecker.yaml (pinned clangsa checkers). Reports: ./build/codechecker/,
# both generated (gitignored). Fails if any finding is reported.
set -uo pipefail
cd "$(dirname "$0")/.."
REPO=$(cd .. && pwd)
PY=$REPO/.venv/bin/python; [ -x "$PY" ] || PY=python3
CC_BIN=$REPO/.venv/bin/codechecker; [ -x "$CC_BIN" ] || CC_BIN=$(command -v codechecker)
[ -n "$CC_BIN" ] || { echo "codechecker not found (uv pip install -r requirements.txt)"; exit 1; }

"$PY" tools/gen_compile_db.py || exit 1
rm -rf build/codechecker
"$CC_BIN" analyze compile_commands.json -o build/codechecker --config codechecker.yaml 2>&1 \
    | grep -v -i "authlib\|joserfc\|compatible before" || true

parsed=$("$CC_BIN" parse build/codechecker 2>/dev/null || true)
count=$(printf '%s\n' "$parsed" | grep -oE "Found [0-9]+ defect\(s\)" | awk '{s+=$2} END {print s+0}')
echo "codechecker: $count finding(s), pinned rules in codechecker.yaml"
if [ "$count" -gt 0 ]; then
    printf '%s\n' "$parsed" | grep -E "^\[|Found [0-9]+ defect" | head -20
    exit 1
fi
echo "codechecker: clean"

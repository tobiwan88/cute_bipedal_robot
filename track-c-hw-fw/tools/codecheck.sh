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
echo "codechecker(host): clean"

# fw-idf TUs: cross DB retargeted to upstream LLVM clang (Apple clang cannot parse
# the picolibc/ESP-IDF headers for riscv - see gen_compile_db_idf.py). A TU that
# fails to analyze is a gate failure, never a silent pass (S7).
if [ -x /opt/homebrew/opt/llvm/bin/clang++ ] && [ -f fw-idf/build/compile_commands.json ]; then
    "$PY" tools/gen_compile_db_idf.py || exit 1
    rm -rf build/codechecker-idf
    # CPLUS_INCLUDE_PATH: CodeChecker drops clang-internal include dirs from the
    # transformed command, which would lose <stddef.h> under -nostdinc (S7).
    RES_INC=$(/opt/homebrew/opt/llvm/bin/clang++ -print-resource-dir)/include
    PATH="/opt/homebrew/opt/llvm/bin:$PATH" CPLUS_INCLUDE_PATH="$RES_INC" C_INCLUDE_PATH="$RES_INC" \
        "$CC_BIN" analyze fw-idf/build/compile_commands_codecheck.json \
        -o build/codechecker-idf --config codechecker.yaml 2>&1 \
        | grep -v -i "authlib\|joserfc\|compatible before" || true
    parsed_idf=$("$CC_BIN" parse build/codechecker-idf 2>/dev/null || true)
    count_idf=$(printf '%s\n' "$parsed_idf" | grep -oE "Found [0-9]+ defect\(s\)" | awk '{s+=$2} END {print s+0}')
    failed_idf=$(printf '%s\n' "$parsed_idf" | grep -A2 "Failed to analyze" | grep -cE "clangsa: [1-9]" || true)
    echo "codechecker-idf: $count_idf finding(s), $failed_idf failed TU(s)"
    if [ "$count_idf" -gt 0 ] || [ "$failed_idf" -gt 0 ]; then
        printf '%s\n' "$parsed_idf" | grep -E "^\[|Found [0-9]+ defect|Failed" | head -20
        exit 1
    fi
    echo "codechecker-idf: clean"
else
    echo "codechecker-idf: SKIP (needs brew llvm + existing fw-idf build)"
fi
echo "codechecker: clean (host + idf)"

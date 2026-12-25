#!/usr/bin/env bash
# Local gate: lint hooks (.pre-commit-config.yaml) + tests. --full adds SolidCraft build, STL check, assembly view;
# --allow-skip lets --full pass when a tool is missing; --fw-only runs only the firmware host tests (pre-push hook).
set -uo pipefail
cd "$(dirname "$0")/.."
full=0; allow_skip=0; fw_only=0
for a in "$@"; do case "$a" in --full) full=1;; --allow-skip) allow_skip=1;; --fw-only) fw_only=1;; esac; done
SK=.agents/skills/solidcraft-cad/scripts
PY=python3; [ -x .venv/bin/python ] && PY="$PWD/.venv/bin/python"
fail=0; skip=0
step() { echo "== $1"; }
run()  { "$@" || { echo "FAIL: $*"; fail=1; }; }
skipped() { echo "SKIP $1"; skip=1; if [ $full = 1 ] && [ $allow_skip = 0 ]; then echo "FAIL: skipped in --full (use --allow-skip)"; fail=1; fi; }

host_cmake_test() { # <source-dir> <build-dir>; macOS SDK tapi retry
    local src=$1 build=$2
    rm -rf "$build"
    if cmake -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release && cmake --build "$build" && ctest --test-dir "$build" --output-on-failure; then
        return 0
    fi
    if [ "$(uname)" = Darwin ]; then
        local sdk
        sdk=$(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX2[0-6]*.sdk 2>/dev/null | sort -V | tail -1)
        if [ -n "$sdk" ]; then
            echo "host_cmake_test: retry $src with SDKROOT=$sdk"
            rm -rf "$build"
            SDKROOT="$sdk" cmake -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release &&
                SDKROOT="$sdk" cmake --build "$build" &&
                SDKROOT="$sdk" ctest --test-dir "$build" --output-on-failure && return 0
        fi
    fi
    return 1
}

step "fw-common cmake test"
run host_cmake_test track-c-hw-fw/fw-common track-c-hw-fw/fw-common/build

step "fw-app cmake test"
run host_cmake_test track-c-hw-fw/fw-app track-c-hw-fw/fw-app/build
[ $fw_only = 1 ] && { [ $fail = 0 ] && exit 0 || exit 1; }

step "calc"
run python3 -I tools/calc/stack_check.py
run python3 -I tools/calc/mass_budget.py --selftest
run python3 -I tools/calc/mass_budget.py

step "cad gate logic"
run python3 -I $SK/verdict.py --selftest
run python3 -I $SK/sc_build.py --selftest
run $PY $SK/dfa_checks.py --selftest

step "lint hooks (ruff, ty, clang-format, codechecker, privacy)"
if [ -x .venv/bin/pre-commit ]; then
  run .venv/bin/pre-commit run --all-files --hook-stage pre-commit
else skipped "lint hooks (uv pip install -r requirements.txt)"; fi

step "sts_bench selftest"; run $PY -I track-c-hw-fw/bench/sts_bench.py --selftest

if $PY -c "import mujoco" 2>/dev/null; then
  step "sim"
  run $PY track-b-sim/gen_mjcf.py >/dev/null
  (cd track-b-sim && $PY stand_test.py | tail -1 | grep -q "RESULT: PASS") && echo "stand_test: PASS" || { echo "FAIL: stand_test"; fail=1; }
  run $PY track-b-sim/walk_gen.py >/dev/null
  run $PY track-b-sim/bunny_env.py
else skipped "sim (no MuJoCo; install requirements.txt in .venv)"; fi

if [ $full = 1 ]; then
  if command -v solidcraft-cli >/dev/null 2>&1 || [ -x /Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli ]; then
    step "solidcraft parts"; run python3 -I $SK/sc_build.py
    step "stl_check"; run $PY $SK/stl_check.py
    if $PY -c "import mujoco, trimesh" 2>/dev/null; then
      step "assembly_view"; run $PY tools/cad/assembly_view.py --selftest; run $PY tools/cad/assembly_view.py --no-glb --no-png --strict --mirror-right-leg --pose hip_limits; run $PY tools/cad/assembly_view.py --no-glb --strict --mirror-right-leg
    else skipped "assembly_view (no MuJoCo/trimesh)"; fi
  else skipped "solidcraft parts, stl_check, assembly_view (no solidcraft-cli)"; fi
fi

KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
if [ -x "$KPY" ]; then step "mainboard return paths"; run "$KPY" -I tools/ecad/return_path_audit.py --check 2>/dev/null; fi

step "ecad wrapper selftest"; run python3 -I .agents/skills/kicad-review/scripts/review.py --selftest

if [ $fail = 0 ]; then [ $skip = 1 ] && echo "check OK (with SKIP)" || echo "check OK"; else echo "check FAILED"; exit 1; fi

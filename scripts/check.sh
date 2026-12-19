#!/usr/bin/env bash
# Local gate. scripts/check.sh = quick; --full adds the SolidCraft build, STL check and assembly view;
# --allow-skip lets --full pass when a tool is missing (a skip is never a pass otherwise).
set -uo pipefail
cd "$(dirname "$0")/.."
full=0; allow_skip=0
for a in "$@"; do case "$a" in --full) full=1;; --allow-skip) allow_skip=1;; esac; done
SK=.agents/skills/solidcraft-cad/scripts
PY=python3; [ -x .venv/bin/python ] && PY="$PWD/.venv/bin/python"
fail=0; skip=0
step() { echo "== $1"; }
run()  { "$@" || { echo "FAIL: $*"; fail=1; }; }
skipped() { echo "SKIP $1"; skip=1; if [ $full = 1 ] && [ $allow_skip = 0 ]; then echo "FAIL: skipped in --full (use --allow-skip)"; fail=1; fi; }

step "calc"
run python3 -I tools/calc/stack_check.py
run python3 -I tools/calc/mass_budget.py --selftest
run python3 -I tools/calc/mass_budget.py

step "cad gate logic"
run python3 -I $SK/verdict.py --selftest
run python3 -I $SK/sc_build.py --selftest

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

step "clang-format"
fmt_files=$(find track-c-hw-fw/fw-common track-c-hw-fw/fw-app track-c-hw-fw/fw-idf/main \( -name '*.c' -o -name '*.cpp' -o -name '*.h' -o -name '*.hpp' \) | grep -v "/build/" | grep -v -E "bny_config_gen|bny_face_assets_gen")
if command -v clang-format >/dev/null; then
  run clang-format --style=file:track-c-hw-fw/.clang-format --dry-run --Werror $fmt_files
else skipped "clang-format (brew install clang-format)"; fi

step "codechecker"
if [ -x .venv/bin/codechecker ] || command -v codechecker >/dev/null; then
  run bash track-c-hw-fw/tools/codecheck.sh
else skipped "codechecker (uv pip install -r requirements.txt)"; fi

step "sts_bench selftest"; run $PY -I track-c-hw-fw/bench/sts_bench.py --selftest

if $PY -c "import mujoco" 2>/dev/null; then
  step "sim"
  run $PY track-b-sim/gen_mjcf.py >/dev/null
  (cd track-b-sim && $PY stand_test.py | tail -1 | grep -q "RESULT: PASS") && echo "stand_test: PASS" || { echo "FAIL: stand_test"; fail=1; }
  run $PY track-b-sim/walk_gen.py >/dev/null
  run $PY track-b-sim/bunny_env.py
else skipped "sim (no MuJoCo; create .venv, see AGENTS.md)"; fi

if [ $full = 1 ]; then
  if command -v solidcraft-cli >/dev/null 2>&1 || [ -x /Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli ]; then
    step "solidcraft parts"; run python3 -I $SK/sc_build.py
    step "stl_check"; run $PY $SK/stl_check.py
    if $PY -c "import mujoco, trimesh" 2>/dev/null; then
      step "assembly_view"; run $PY tools/cad/assembly_view.py --selftest; run $PY tools/cad/assembly_view.py --no-glb
    else skipped "assembly_view (no MuJoCo/trimesh)"; fi
  else skipped "solidcraft parts, stl_check, assembly_view (no solidcraft-cli)"; fi
fi

step "ecad wrapper selftest"; run python3 -I .agents/skills/kicad-review/scripts/review.py --selftest

step "privacy"; run scripts/privacy-check.sh
if [ $fail = 0 ]; then [ $skip = 1 ] && echo "check OK (with SKIP)" || echo "check OK"; else echo "check FAILED"; exit 1; fi

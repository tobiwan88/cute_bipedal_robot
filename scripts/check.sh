#!/usr/bin/env bash
# Local gate. scripts/check.sh = quick; --full adds the SolidCraft build, STL check and assembly view;
# --allow-skip lets --full pass when a tool is missing (a skip is never a pass otherwise).
set -uo pipefail
cd "$(dirname "$0")/.."
full=0; allow_skip=0
for a in "$@"; do case "$a" in --full) full=1;; --allow-skip) allow_skip=1;; esac; done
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
run python3 -I tools/cad/verdict.py --selftest
run python3 -I tools/cad/sc_build.py --selftest

step "fw-common make test"
fw() { make -s -C track-c-hw-fw/fw-common test; }
if ! fw 2>/tmp/bny_fw_err.$$; then
  # macOS: some Command Line Tools SDKs fail to link; retry with an older SDK
  if [ "$(uname)" = Darwin ] && grep -q "tapi error" /tmp/bny_fw_err.$$; then
    sdk=$(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX2[0-6]*.sdk 2>/dev/null | sort -V | tail -1)
    make -s -C track-c-hw-fw/fw-common clean
    SDKROOT="$sdk" fw || { echo "FAIL: make test"; fail=1; }
  else cat /tmp/bny_fw_err.$$; echo "FAIL: make test"; fail=1; fi
fi
rm -f /tmp/bny_fw_err.$$

step "sts_bench selftest"; run $PY -I track-c-hw-fw/bench/sts_bench.py --selftest

if $PY -c "import mujoco" 2>/dev/null; then
  step "sim"
  (cd track-b-sim && run $PY gen_mjcf.py >/dev/null)
  (cd track-b-sim && $PY stand_test.py | tail -1 | grep -q "RESULT: PASS") && echo "stand_test: PASS" || { echo "FAIL: stand_test"; fail=1; }
else skipped "sim (no MuJoCo; create .venv, see README)"; fi

if [ $full = 1 ]; then
  if command -v solidcraft-cli >/dev/null 2>&1 || [ -x /Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli ]; then
    step "solidcraft parts"; run python3 -I tools/cad/sc_build.py
    step "stl_check"; run $PY tools/cad/stl_check.py
    if $PY -c "import mujoco, trimesh" 2>/dev/null; then
      step "assembly_view"; run $PY tools/cad/assembly_view.py --selftest; run $PY tools/cad/assembly_view.py --no-glb
    else skipped "assembly_view (no MuJoCo/trimesh)"; fi
  else skipped "solidcraft parts, stl_check, assembly_view (no solidcraft-cli)"; fi
fi

step "ecad wrapper selftest"; run python3 -I .agents/skills/kicad-review/scripts/review.py --selftest

step "privacy"; run scripts/privacy-check.sh
if [ $fail = 0 ]; then [ $skip = 1 ] && echo "check OK (with SKIP)" || echo "check OK"; else echo "check FAILED"; exit 1; fi

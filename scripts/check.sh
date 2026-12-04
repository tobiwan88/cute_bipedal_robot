#!/usr/bin/env bash
# Local gate for Pebble-Walker: config checks, firmware host tests, bench selftest, sim (if MuJoCo), privacy.
#   scripts/check.sh          quick gate
#   scripts/check.sh --full   also SolidCraft build, STL check, assembly view, regenerated MJCF + stand test
#   scripts/check.sh --full --drawings   also print-review drawings + print analysis (~8 min)
set -uo pipefail
cd "$(dirname "$0")/.."
full=0; drawings=0
for a in "$@"; do case "$a" in --full) full=1;; --drawings) drawings=1;; esac; done
PY=python3; [ -x .venv/bin/python ] && PY="$PWD/.venv/bin/python"
fail=0; skip=0
step() { echo "== $1"; }
run()  { if "$@"; then :; else echo "FAIL: $*"; fail=1; fi; }

step "stack_check";  run python3 -I tools/calc/stack_check.py --selftest; run python3 -I tools/calc/stack_check.py
step "mass_budget"; run python3 -I tools/calc/mass_budget.py --selftest; run python3 -I tools/calc/mass_budget.py

step "part_checks"; run python3 -I tools/cad/part_checks.py --selftest; run python3 -I tools/cad/part_checks.py

step "fw-common make test"
fw() { make -s -C track-c-hw-fw/fw-common test; }
if ! fw 2>/tmp/pw_fw_err.$$; then
  # macOS: some Command Line Tools ship a default SDK whose libSystem.tbd the linker cannot parse; retry with an older SDK
  if [ "$(uname)" = Darwin ] && grep -q "tapi error" /tmp/pw_fw_err.$$; then
    sdk=$(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX2[0-6]*.sdk 2>/dev/null | sort -V | tail -1)
    echo "retrying with SDKROOT=$(basename "$sdk")"; make -s -C track-c-hw-fw/fw-common clean
    SDKROOT="$sdk" fw || { echo "FAIL: make test"; fail=1; }
  else cat /tmp/pw_fw_err.$$; echo "FAIL: make test"; fail=1; fi
fi
rm -f /tmp/pw_fw_err.$$

step "sts_bench selftest"; run $PY -I track-c-hw-fw/bench/sts_bench.py --selftest

if $PY -c "import mujoco" 2>/dev/null; then
  step "sim"
  if [ $full = 1 ]; then (cd track-b-sim && run $PY gen_mjcf.py >/dev/null); fi
  (cd track-b-sim && $PY stand_test.py | tail -1 | grep -q "RESULT: PASS") || { echo "FAIL: stand_test"; fail=1; }
  [ $fail = 0 ] && echo "stand_test: PASS"
else echo "SKIP sim (no MuJoCo; create .venv, see README)"; skip=1; fi

if [ $full = 1 ]; then
  if $PY -c "import cadquery" 2>/dev/null; then
    step "cad"; (cd track-a-cad && $PY pw_parts.py) || { echo "FAIL: pw_parts"; fail=1; }
  else echo "SKIP cad (no CadQuery)"; skip=1; fi
fi

if [ $full = 1 ]; then
  if command -v solidcraft-cli >/dev/null 2>&1 || [ -x /Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli ]; then
    step "solidcraft parts"; run python3 -I tools/cad/sc_build.py
  else echo "SKIP solidcraft parts (no solidcraft-cli)"; skip=1; fi
  step "stl_check"; run $PY tools/cad/stl_check.py
  step "assembly_view"; run $PY tools/cad/assembly_view.py --selftest; run $PY tools/cad/assembly_view.py --no-glb
  if [ $drawings = 1 ]; then
    step "drawings"; run $PY tools/cad/sc_drawings.py
    step "print_analysis"; run $PY tools/cad/print_analysis.py --selftest; run $PY tools/cad/print_analysis.py
  fi
fi

step "skills"; run python3 -I tools/skills_check.py

step "ecad wrapper selftest"; run python3 -I .agents/skills/kicad-review/scripts/review.py --selftest

step "privacy"; run scripts/privacy-check.sh
[ $fail = 0 ] && { [ $skip = 1 ] && echo "check OK (with SKIP)" || echo "check OK"; } || { echo "check FAILED"; exit 1; }

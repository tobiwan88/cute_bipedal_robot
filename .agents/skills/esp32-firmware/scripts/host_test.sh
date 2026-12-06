#!/usr/bin/env bash
# Host unit tests of a C library: scripts/host_test.sh [dir with a Makefile 'test' target, default .]
# macOS: some Command Line Tools SDKs fail to link ("tapi error"); retry once with an older SDK.
set -uo pipefail
dir="${1:-.}"; err=$(mktemp)
trap 'rm -f "$err"' EXIT
t() { make -s -C "$dir" test; }
if t 2>"$err"; then exit 0; fi
if [ "$(uname)" = Darwin ] && grep -q "tapi error" "$err"; then
  sdk=$(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX2[0-6]*.sdk 2>/dev/null | sort -V | tail -1)
  [ -n "$sdk" ] || { cat "$err"; exit 1; }
  make -s -C "$dir" clean
  SDKROOT="$sdk" t
else cat "$err"; exit 1; fi

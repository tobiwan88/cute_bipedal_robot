#!/usr/bin/env bash
# Scan tracked files and the staged diff for private data (public repository). Adapted from Christmas-Ornament.
# Extra patterns: .privacy-patterns (gitignored, one regex per line: names, hosts, ids).
# Paths to skip: .privacy-ignore (committed, one git pathspec per line; # comments).
set -u
cd "$(dirname "$0")/.."
pat=(
  '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}'                 # MAC address
  '192\.168\.[0-9]+\.[0-9]+|10\.[0-9]+\.[0-9]+\.[0-9]+' # LAN IP
  '/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+'       # home path
  '/dev/(cu|tty)\.(usb|SLAB|wch)[A-Za-z0-9_-]+'        # macOS serial port
  '/dev/serial/by-id/[^ ]+'                            # Linux serial id (carries adapter serial number)
  '(ssid|password|passwd|secret|api[_-]?key|token)[" ]*[:=][" ]*"[^"]{4,}"'  # credential-looking literals
  'BEGIN [A-Z ]*PRIVATE KEY'
)
[ -f .privacy-patterns ] && while IFS= read -r l; do [ -n "$l" ] && pat+=("$l"); done < .privacy-patterns
skip=(':!scripts/privacy-check.sh' ':!*.stl' ':!*.onnx')
[ -f .privacy-ignore ] && while IFS= read -r l; do
  case "$l" in ''|'#'*) ;; *) skip+=(":!$l") ;; esac
done < .privacy-ignore
rc=0
for p in "${pat[@]}"; do
  hits=$( { git grep -n -I -E -e "$p" -- . "${skip[@]}" ; git diff --cached -U0 -- . "${skip[@]}" | grep -E -e "^\+[^+]" | grep -E -e "$p" ; } 2>/dev/null | grep -v -e 'XXXX' | head -5)
  [ -n "$hits" ] && { echo "privacy: pattern /$p/"; echo "$hits" | cut -c1-160 | sed 's/^/  /'; rc=1; }
done
# STEP exports: author/organisation fields must stay generic
for f in $(git ls-files '*.step' '*.stp' 2>/dev/null); do
  author=$(head -c 2000 "$f" | tr -d '\n' | sed -nE "s/.*FILE_NAME\('[^']*','[^']*',\( *'([^']*)'.*/\1/p")
  case "$author" in ''|Author|Unknown) ;; *) echo "privacy: STEP header author '$author' in $f"; rc=1 ;; esac
done
[ $rc -eq 0 ] && echo "privacy-check: clean" || echo "privacy-check: FINDINGS (review above)"
exit $rc

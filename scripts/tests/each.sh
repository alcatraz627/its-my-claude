#!/usr/bin/env bash
# Runs every test file in the folders given (paths from scripts/), a few at once, and names the ones that fail.
# A name may also be one file. Prints "N test files passed", which suites.json counts.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
export HOOK_TEST=1
one() {
  local out
  # A test that needs packages says so in its own "Run: uv run --with ..." line.
  local with; with=$(sed -n 's/^Run: \(uv run .*\) python3 .*/\1/p' "$1" | head -1)
  case "$1" in *.py) out=$($with python3 "$1" 2>&1 </dev/null) ;; *) out=$(bash "$1" 2>&1 </dev/null) ;; esac && { echo "ok   $1"; return 0; }
  echo "RED  $1"; printf '%s\n' "$out" | rg -i -m 6 'fail|error|ko ' | sed 's/^/       /'
  return 1
}
export -f one
files=$(for t in "$@"; do if [ -f "$t" ]; then echo "$t"; else fd -t f -d 2 '\.test\.(py|sh)$|^test[_-].*\.(py|sh)$' "$t" --exclude retired --exclude fixtures --exclude templates; fi; done | sort -u)
[ -n "$files" ] || { echo "0 test files passed"; exit 1; }
printf '%s\n' "$files" | xargs -P 4 -I{} bash -c 'one "$1"' _ {}; code=$?
[ "$code" = 0 ] && echo "$(printf '%s\n' "$files" | wc -l | tr -d ' ') test files passed"
exit "$code"

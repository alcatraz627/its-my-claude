#!/usr/bin/env bash
# Checks 62-archive-session-state.sh against a throwaway HOME: old state is
# archived and removed, recent state and event logs stay, and the tarball holds
# exactly what was removed.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# Kept outside tasks/, because run.sh runs every *.sh there at login.
SCRIPT="$HERE/tasks/62-archive-session-state.sh"
fails=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

T=$(mktemp -d)
C="$T/.claude"
mkdir -p "$C/keepwarm" "$C/usage5h" "$C/tasks-pins"
echo '{}' > "$C/keepwarm/old-1.json"
echo 'tok' > "$C/keepwarm/old-1.waiter"
echo '{}' > "$C/keepwarm/new-1.json"
echo '{"ev":"x"}' > "$C/keepwarm/events.jsonl"
: > "$C/usage5h/old-2.json.lock"
echo '{}' > "$C/tasks-pins/old-3"
touch -t 202609010000 "$C/keepwarm/old-1.json" "$C/keepwarm/old-1.waiter" "$C/keepwarm/events.jsonl" \
  "$C/usage5h/old-2.json.lock" "$C/tasks-pins/old-3"

out=$(HOME="$T" bash "$SCRIPT" --dry-run)
check "dry run says what it would archive" '[[ "$out" == *"keepwarm"*"would archive 2 of 4"* ]]'
check "dry run moves nothing" '[ -f "$C/keepwarm/old-1.json" ]'

HOME="$T" bash "$SCRIPT" > /dev/null
check "old state files are removed" '[ ! -f "$C/keepwarm/old-1.json" ] && [ ! -f "$C/keepwarm/old-1.waiter" ]'
check "recent state stays" '[ -f "$C/keepwarm/new-1.json" ]'
check "an old event log stays" '[ -f "$C/keepwarm/events.jsonl" ]'
check "a missing folder is skipped" '[ ! -d "$C/.session-atone-slugs" ]'
tb=$(ls "$C/archive/session-state/"keepwarm-*.tar.gz 2>/dev/null | head -n 1)
check "the tarball holds what was removed" '[ -n "$tb" ] && [ "$(tar -tzf "$tb" | sort | tr "\n" " ")" = "old-1.json old-1.waiter " ]'
check "it unpacks back into place" 'tar -xzf "$tb" -C "$C/keepwarm" && [ -f "$C/keepwarm/old-1.json" ]'
check "empty lock files are archived too" 'ls "$C/archive/session-state/"usage5h-*.tar.gz > /dev/null 2>&1 && [ ! -f "$C/usage5h/old-2.json.lock" ]'

rm -rf "$T"
echo
[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
exit "$fails"

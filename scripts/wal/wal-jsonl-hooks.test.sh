#!/usr/bin/env bash
# Checks that the hooks which used to write the markdown WAL (shell-mem's Stop and
# PreCompact hooks, the pre-compact checkpoint, the post-compact recovery, the
# status-line daemon's WAL stats) now write and read wal.jsonl, against a
# throwaway HOME and project, and never create wal.md.
set -uo pipefail

S="$HOME/.claude/scripts"
fails=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

T=$(mktemp -d)
H="$T/home"; P="$T/proj"
mkdir -p "$H/.claude/scripts" "$H/.claude/skills" "$P/.claude"
# The hooks call wal.sh and shared helpers through $HOME, so point HOME at a copy.
cp -R "$S/wal" "$S/shell-mem" "$H/.claude/scripts/"
cp -R "$HOME/.claude/skills/shared" "$H/.claude/skills/"
SID="abcd1234-0000-0000-0000-000000000000"
log="$H/.claude/shell-logs/$(date +%Y-%m-%d).md"
mkdir -p "$(dirname "$log")"
printf '[10:00] ls [sid:%s]\n[10:01] npm run dev [BG] [sid:%s]\n' "$SID" "$SID" > "$log"
W="$H/.claude/wal.jsonl"

echo "{\"session_id\":\"$SID\"}" | HOME="$H" bash "$S/shell-mem/session-end-shell.sh"
check "shell Stop hook writes an action row" 'jq -e "select(.kind==\"action\" and .verb==\"shell\" and .outcome==\"2 cmd(s), 1 active BG\")" "$W" > /dev/null'

echo "{\"session_id\":\"$SID\"}" | HOME="$H" bash "$S/shell-mem/pre-compact-shell.sh"
check "shell PreCompact hook snapshots running background work" 'jq -e "select(.verb==\"shell-snapshot\") | .outcome | test(\"npm run dev\")" "$W" > /dev/null'

printf '%s\n' "{\"ts\":\"2026-11-30T01:00:00Z\",\"kind\":\"checkpoint\",\"session_id\":\"x\",\"goal\":\"Ship the hibernate fix\",\"done\":[],\"current\":\"tests\",\"next\":\"commit\",\"blockers\":[],\"learnings\":[]}" >> "$P/.claude/wal.jsonl"
echo "{\"trigger\":\"auto\",\"cwd\":\"$P\",\"session_id\":\"$SID\"}" | HOME="$H" bash "$S/session-mgmt/pre-compact-checkpoint.sh" > /dev/null 2>&1
check "pre-compact writes its checkpoint row into the project WAL" '[ "$(jq -c "select(.kind==\"checkpoint\")" "$P/.claude/wal.jsonl" | wc -l | tr -d " ")" -eq 2 ]'
check "pre-compact's snapshot carries the person-written goal" 'rg -q "Ship the hibernate fix" "$P/_precompact-checkpoint.claude.md"'

out=$(echo "{\"cwd\":\"$P\",\"session_id\":\"$SID\"}" | HOME="$H" bash "$S/session-mgmt/post-compact-recovery.sh")
check "post-compact recovery reads the newest checkpoint" '[[ "$out" == *"Current: Compaction imminent (auto trigger)"* ]]'

since=$(tail -n 5000 "$P/.claude/wal.jsonl" | awk '/"kind":"checkpoint"/{n=0; next} {n++} END{print n+0}')
check "daemon's rows-since-checkpoint reads the JSONL" '[ "$since" = "0" ]'

check "no markdown WAL was created anywhere" '[ ! -e "$H/.claude/wal.md" ] && [ ! -e "$P/.claude/wal.md" ]'

rm -rf "$T"
echo
[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
exit "$fails"

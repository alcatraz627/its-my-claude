#!/usr/bin/env bash
# Runs the transcript archive on a made-up projects folder. Run: bash archive-transcripts.test.sh
set -uo pipefail
SUT="$(cd "$(dirname "$0")" && pwd)/archive-transcripts.sh"
T=$(mktemp -d); trap 'command rm -rf "$T"' EXIT
pass=0; fail=0
ok() { if eval "$2"; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $1"; fi; }
run() { ARCHIVE_SRC="$T/src" ARCHIVE_DST="$T/dst" ARCHIVE_LOG="$T/log" ARCHIVE_SETTINGS="$T/settings.json" bash "$SUT"; }

mkdir -p "$T/src/-proj a/sub" "$T/dst/-gone"
echo new > "$T/src/-proj a/new.jsonl"
echo old > "$T/src/-proj a/sub/old.jsonl"
echo note > "$T/src/-proj a/old.txt"
echo only > "$T/dst/-gone/kept.jsonl"
touch -t "$(date -v-340d +%Y%m%d%H%M)" "$T/src/-proj a/sub/old.jsonl" "$T/src/-proj a/old.txt"

echo '{"cleanupPeriodDays": 365}' > "$T/settings.json"
run; rc=$?
ok "exits clean" '[ $rc = 0 ]'
ok "a transcript in its last 30 days is saved" 'cmp -s "$T/src/-proj a/sub/old.jsonl" "$T/dst/-proj a/sub/old.jsonl"'
ok "a recent one is not kept twice" '[ ! -e "$T/dst/-proj a/new.jsonl" ]'
ok "other files are left alone" '[ ! -e "$T/dst/-proj a/old.txt" ]'
ok "an archived one with no live copy stays" '[ -s "$T/dst/-gone/kept.jsonl" ]'
ok "the log line is the one the daily run looks for" 'rg -q "T\S+  archived: 2 transcripts" "$T/log"'

echo '{}' > "$T/settings.json"
run
ok "with the 30-day default, everything is saved" '[ -s "$T/dst/-proj a/new.jsonl" ]'

echo "$pass passed, $fail failed"; [ "$fail" = 0 ]

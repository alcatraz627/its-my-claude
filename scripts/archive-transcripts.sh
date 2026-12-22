#!/usr/bin/env bash
# archive-transcripts.sh
#
# Saves a session transcript shortly before Claude Code would delete it.
#
# Claude Code removes transcripts under ~/.claude/projects/ that nothing has touched for
# `cleanupPeriodDays` (settings.json). This job copies each one to the archive in its last
# 30 days there. The archive is never pruned, so it holds only what projects/ no longer has
# or is about to lose, and nothing is kept twice for a year.
#
# Runs daily from scripts/daily-run/jobs.json. Test overrides: ARCHIVE_SRC, ARCHIVE_DST,
# ARCHIVE_LOG, ARCHIVE_SETTINGS. Test: archive-transcripts.test.sh

set -euo pipefail

SRC="${ARCHIVE_SRC:-$HOME/.claude/projects}"
DST="${ARCHIVE_DST:-$HOME/.claude/archive/transcripts}"
LOG="${ARCHIVE_LOG:-$HOME/.claude/archive/archive.log}"
SETTINGS="${ARCHIVE_SETTINGS:-$HOME/.claude/settings.json}"

# Claude Code's own default is 30 days, which makes every transcript a last-30-days one.
keep=$(jq -r '.cleanupPeriodDays // 30' "$SETTINGS" 2>/dev/null || echo 30)
case "$keep" in ''|*[!0-9]*) keep=30 ;; esac
age=$(( keep > 30 ? keep - 30 : 0 ))

mkdir -p "$DST"
list=$(mktemp)
trap 'command rm -f "$list"' EXIT
cd "$SRC"
if [ "$age" -gt 0 ]; then
  find . -name '*.jsonl' -type f -mtime +"$age" -print0 > "$list"
else
  find . -name '*.jsonl' -type f -print0 > "$list"
fi
[ ! -s "$list" ] || rsync -a --from0 --files-from="$list" "$SRC/" "$DST/"

count=$(find "$DST" -name '*.jsonl' | wc -l | tr -d ' ')
size=$(du -sh "$DST" | cut -f1)
printf '%s  archived: %s transcripts, %s total\n' \
    "$(date '+%Y-%m-%dT%H:%M:%S')" "$count" "$size" >> "$LOG"

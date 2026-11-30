#!/usr/bin/env bash
# 63-index-check.sh: keep the folder map current and catch index entries that
# point at nothing.
#
# Regenerates the FOLDERS.md census (it once went 51 days stale and then
# condemned live folders as debris), then checks that every path the LOOKUP.md
# and FOLDERS.md tables name still exists. Dead entries land in
# ~/.claude/state/index-check.txt, which the session-start health check reports.
#
# Usage: 63-index-check.sh [--dry-run]
#
# REVIVAL: nothing to undo; the census is rebuilt from disk and the report is
# rewritten on every run.

set -uo pipefail

S="${HOME}/.claude/scripts"
if [[ "${1:-}" == "--dry-run" ]]; then
  echo "63-index-check: DRY RUN (census not rewritten)"
  python3 "$S/index-check.py" --report "$(mktemp)"
  exit 0
fi
bash "$S/folders-index.sh"
python3 "$S/index-check.py"

#!/usr/bin/env bash
# 62-archive-session-state.sh: pack away per-session state files from sessions
# that ended long ago, so these folders hold only recent sessions.
#
# keep-warm, usage5h, the atone circuit breaker and /tasks each keep one small
# file per session and look up only their own session's file. Nothing ever
# removed them, so the folders grew without limit (2,520 files in keepwarm/ by
# 2026-11-30). This moves files untouched for longer than the window into one
# dated tarball per folder under ~/.claude/archive/session-state/, so nothing
# is lost; a file can be pulled back with tar -xzf.
#
# Never touched: any *.jsonl (the event logs are the history these tools keep),
# anything newer than the window, and subfolders.
#
# Usage: 62-archive-session-state.sh [--dry-run] [--days N]
#
# REVIVAL: tar -xzf ~/.claude/archive/session-state/<folder>-<stamp>.tar.gz -C ~/.claude/<folder>
# (a leading dot is dropped from the tarball name: .session-atone-slugs -> session-atone-slugs-*).

set -uo pipefail

CLAUDE="${HOME}/.claude"
ARCHIVE="${CLAUDE}/archive/session-state"
DRY_RUN=0
DAYS=30
DIRS=(keepwarm usage5h .session-atone-slugs tasks-pins)

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --days) DAYS="${2:-30}"; shift ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
  shift
done

stamp=$(date +%Y%m%d-%H%M%S)
(( DRY_RUN )) && echo "62-archive-session-state: DRY RUN (nothing moved)"

for name in "${DIRS[@]}"; do
  dir="$CLAUDE/$name"
  [ -d "$dir" ] || { printf '  %-22s (absent)\n' "$name"; continue; }
  list=$(mktemp)
  # Relative names, so the tarball unpacks back into the same folder.
  (cd "$dir" && find . -maxdepth 1 -type f ! -name '*.jsonl' -mtime "+${DAYS}" -print | sed 's#^\./##') > "$list"
  total=$(find "$dir" -maxdepth 1 -type f | wc -l | tr -d ' ')
  n=$(wc -l < "$list" | tr -d ' ')
  if [ "$n" -eq 0 ] || (( DRY_RUN )); then
    printf '  %-22s would archive %d of %d (>%dd)\n' "$name" "$n" "$total" "$DAYS"
    rm -f "$list"; continue
  fi
  mkdir -p "$ARCHIVE"
  tarball="$ARCHIVE/${name#.}-${stamp}.tar.gz"
  # Remove the originals only after the tarball reads back with every file in it.
  if tar -czf "$tarball" -C "$dir" -T "$list" 2>/dev/null \
     && [ "$(tar -tzf "$tarball" 2>/dev/null | wc -l | tr -d ' ')" -eq "$n" ]; then
    while IFS= read -r f; do rm -f "$dir/$f"; done < "$list"
    printf '  %-22s archived %d of %d (>%dd) -> %s\n' "$name" "$n" "$total" "$DAYS" "${tarball#"$CLAUDE"/}"
  else
    rm -f "$tarball"
    printf '  %-22s FAILED to write the archive; nothing removed\n' "$name"
  fi
  rm -f "$list"
done

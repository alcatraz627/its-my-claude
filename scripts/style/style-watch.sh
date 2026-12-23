#!/usr/bin/env bash
# style-watch.sh: look over the writing in the files a session changed, once, when its work is finished.
#
# Runs by itself at the end of a /core-dump, or by hand. Nothing waits for it: the looking is
# done by a background worker, and its notes arrive with the next message in the same project
# (hinters/02-style-watch.sh). Files a reviewer already passed, scratch and unchanged files are
# left out. It is not a hook, so no turn is held by it.
#
# Usage: style-watch.sh [<session id>] [<project folder>]     defaults: this session, this folder
# Mute:  touch ~/.claude/.no-style-watch
set -uo pipefail

[ -f "$HOME/.claude/.no-style-watch" ] && exit 0
command -v jq >/dev/null 2>&1 || exit 0
SID="${1:-${CLAUDE_CODE_SESSION_ID:-}}"; CWD="${2:-$PWD}"
[ -n "$SID" ] || { echo "style-watch: which session? style-watch.sh <session id>" >&2; exit 2; }
SID8="${SID:0:8}"
TRACKER="/tmp/claude-edited-files-$SID8"
[ -f "$TRACKER" ] || { echo "style-watch: no files changed"; exit 0; }

STYLE_DIR="${STYLE_WATCH_DIR:-$HOME/.claude/style}"
PROCESSED="$STYLE_DIR/.watch-processed-$SID8"
LOG="${STYLE_WATCH_LOG:-$HOME/.claude/logs/style-watch.jsonl}"
BATCH="/tmp/style-watch-batch-$SID8"

# Read once for the whole list: the log is large, and reading it per file took up to a minute.
PASSED=$(rg --no-filename '"kind":"critic-pass"' "$LOG" 2>/dev/null | jq -r '.sha // empty' 2>/dev/null)

: > "$BATCH"
while IFS= read -r f; do
  [ -f "$f" ] || continue
  case "$f" in
    */style/derived/*|*/_*.claude.md|*.jsonl|*/.git/*|/tmp/*|/private/tmp/*|*/.claude/output/*|*/.claude/assets/*) continue ;;
    *.md|*.ts|*.tsx|*.js|*.jsx|*.py|*.sh) ;;
    *) continue ;;
  esac
  sha=$(shasum -a 256 "$f" 2>/dev/null | cut -d' ' -f1); [ -n "$sha" ] || continue
  rg -qxF "$f:$sha" "$PROCESSED" 2>/dev/null && continue
  case "$PASSED" in *"$sha"*) continue ;; esac
  printf '%s\n' "$f" >> "$BATCH"
done < <(sort -u "$TRACKER")

n=$(wc -l < "$BATCH" | tr -d ' ')
[ "$n" -gt 0 ] || { echo "style-watch: nothing new to look at"; exit 0; }
[ "${STYLE_WATCH_DRY:-0}" = 1 ] && { cat "$BATCH"; exit 0; }
nohup bash "$HOME/.claude/scripts/style/style-watch-worker.sh" "$SID8" "$CWD" "$BATCH" >/dev/null 2>&1 &
echo "style-watch: $n file(s), in the background"

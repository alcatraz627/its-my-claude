#!/usr/bin/env bash
# PreCompact hook. Snapshots active [BG] entries into ~/.claude/wal.jsonl
# so that after compaction, Claude can recover which processes were running.
# Always exits 0.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TAIL_SCRIPT="$SCRIPT_DIR/shell-log-tail.sh"
[ -f "$TAIL_SCRIPT" ] || TAIL_SCRIPT="$SCRIPT_DIR/../shell-log-tail.sh"

export WAL_FILE="$HOME/.claude/wal.jsonl"

INPUT=$(cat 2>/dev/null) || INPUT="{}"
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // "unknown"' 2>/dev/null) || SESSION_ID="unknown"

# Get last 100 log lines (covers most sessions)
TAIL_OUTPUT=$("$TAIL_SCRIPT" 100 2>/dev/null) || exit 0

if [ -z "$TAIL_OUTPUT" ]; then
  exit 0
fi

# Find active BG entries: has [BG] but not [BG:DONE]
ACTIVE_BG=$(echo "$TAIL_OUTPUT" | grep '\[BG\]' | grep -v '\[BG:DONE\]' 2>/dev/null || echo "")

if [ -z "$ACTIVE_BG" ]; then
  exit 0
fi

# One row naming the background processes still running at compaction; shell_tail
# or shell-mem tail shows the full context.
bash "$HOME/.claude/scripts/wal/wal.sh" action "$SESSION_ID" shell-snapshot "active background at compaction" \
  "$(printf '%s' "$ACTIVE_BG" | tr '\n' '|')" 2>/dev/null || true

exit 0

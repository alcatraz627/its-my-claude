#!/usr/bin/env bash
# When the owner asks where things stand, tell the agent to answer with the session
# picture (scripts/goals/session_status.py) instead of a list from memory.
#
# The hook does not make the picture itself: reading the session takes a small model
# about 15 seconds, and this hook holds up the owner's prompt. No hook can print to the
# owner's screen either (features/hooks-tui-limits.md), so the agent shows it.
#
# It also logs what the owner says next, the only sign of whether the answer helped.
#
# Mute: touch ~/.claude/.no-task-table-inject   (machine-wide until removed)
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"

[ -f "$HOME/.claude/.no-task-table-inject" ] && exit 0
command -v jq >/dev/null 2>&1 || exit 0

INPUT=$(cat 2>/dev/null) || exit 0
PROMPT=$(printf '%s' "$INPUT" | jq -r '.prompt // .user_prompt // .message // empty' 2>/dev/null)
SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
[ -n "$PROMPT" ] || exit 0

# Never fire on machine traffic. A task-notification or a system reminder is not
# the owner asking for anything.
case "$PROMPT" in
  '<task-notification'*|'[SYSTEM'*|'Caveat:'*|'<local-command'*) exit 0 ;;
  # A cron wake or heartbeat is the lane talking to itself. 12 of the first 24
  # reaction rows were wake prompts, each flagged "again" by their own repeated
  # text, and the owner's real next words after the render were never counted
  # (2026-09-08). The render marker is left in place so his prompt still is.
  'Wake check'*|'Heartbeat'*) exit 0 ;;
esac

SID8="${SID:0:8}"
STATE="/tmp/claude-task-table-${SID8:-unknown}"

# The owner's next message after a render is the only instrument that says
# whether the render helped (alignment check 2; owner "go" 2026-09-08). One row
# per render, appended on the first owner prompt within 30 minutes of it; the
# marker is then consumed so a second prompt is not counted. Nothing is injected.
REACT_LOG="$HOME/.claude/logs/tasks-render-reactions.jsonl"
if [ -f "$STATE" ]; then
  rendered_at=$(cat "$STATE" 2>/dev/null || echo 0)
  case "$rendered_at" in ''|*[!0-9]*) rendered_at=0 ;; esac
  now=$(date +%s); since=$((now - rendered_at))
  if [ "$rendered_at" -gt 0 ] && [ "$since" -le 1800 ]; then
    flags=$(printf '%s' "$PROMPT" | rg -oi 'again|still|validate me|not helpful|wtf|what the fuck|useless|word salad|lost in the weeds|^stop |focus|wrong|nonsense|not what i|inconsequential|^no[ ,.]|^/atone|^/pin-for-dream' 2>/dev/null | tr 'A-Z' 'a-z' | sort -u | tr '\n' ',' | sed 's/,$//')
    cwd=$(printf '%s' "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)
    mkdir -p "$(dirname "$REACT_LOG")"
    jq -cn --arg ts "$now" --arg sid "$SID8" --arg cwd "$cwd" --arg since "$since" \
          --arg head "$(printf '%s' "$PROMPT" | head -c 300)" --arg flags "$flags" \
          '{ts:($ts|tonumber), sid8:$sid, project:$cwd, seconds_since_render:($since|tonumber), prompt_head:$head, flags:($flags|split(",")|map(select(.!="")))}' \
          >> "$REACT_LOG" 2>/dev/null || true
    trash "$STATE" 2>/dev/null || true
  fi
fi

# Only the owner's own words count: a paste or a code block can say "status report" too.
# The phrases come from real asks. Add one from an observed miss, never from a guess.
WORDS=$(printf '%s' "$PROMPT" | perl -0pe 's/<pasted_content.*?<\/pasted_content[^>]*>//gs; s/```.*?```//gs' 2>/dev/null)
case "$WORDS" in /*) exit 0 ;; esac
printf '%s' "$WORDS" | rg -qi \
  -e 'task ?list|todo list|task table|show me all|list again|show me the (queue|list)|entire task|full (task|todo)|remaining tasks|show.*statuses' \
  -e "\\bwhat(.?s| is| all is| all| else is| all.?s)? (all )?(is )?(done|left|next|pending|remaining)\\b" \
  -e '\bwhat (all |else )?(do you )?needs? (from )?me\b' \
  -e '\bstatus (update|report|check)\b' \
  -e '\bwhere (are we|do we stand)\b' \
  2>/dev/null || exit 0

date +%s > "$STATE" 2>/dev/null || true
MSG='The owner is asking where things stand. Run this first, and open your reply with its output in a code fence:

  python3 ~/.claude/scripts/goals/session_status.py

It reads this conversation and your task list again, in about 15 seconds. Do not retype it from memory. If a line is wrong, correct your task list, run it again with refresh, and show that. Add below it only what they asked for that it does not say. For every goal in every project they mean ~/.claude/scripts/goals/views/path.py --all instead. Guide: ~/.claude/skills/tasks/SKILL.md'
jq -n --arg c "$MSG" '{hookSpecificOutput:{hookEventName:"UserPromptSubmit", additionalContext:$c}}'
exit 0

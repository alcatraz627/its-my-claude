#!/usr/bin/env bash
# Stops Claude Code from compacting a session on its own, unless the owner told
# that session to keep working through compaction.
#
# The owner's own /compact always goes through. An automatic compaction (context
# full, or the idle pre-expiry one) is refused unless the session opted in with
# `compact-gate.sh on`, which an agent runs when the owner says to keep going
# through compaction. A refused compaction makes no API call, so it costs nothing.
# Every decision and opt-in is logged so compaction can be compared with
# /core-dump + /catchup on real sessions (`compact-gate.sh report`).
#
# Two limits on refusing. Every agent has its own count, so a helper never uses up
# its parent's. And whoever is 90% full always compacts, opted in or not: past the
# end of its context a session answers nothing but "Prompt is too long".
#
# Usage:
#   compact-gate.sh hook      PreCompact hook (payload on stdin); exit 2 refuses
#   compact-gate.sh on|off    opt this session in or out (uses CLAUDE_CODE_SESSION_ID)
#   compact-gate.sh status | report
# Machine-wide mute (every session may auto-compact): touch ~/.claude/.no-compact-gate

set -uo pipefail

DIR="${COMPACT_GATE_DIR:-/tmp/claude-compact-through}"
MUTE="${COMPACT_GATE_MUTE:-$HOME/.claude/.no-compact-gate}"
LOG="${COMPACT_GATE_LOG:-$HOME/.claude/compact-gate/events.jsonl}"
FULL_AT="${COMPACT_GATE_FULL_AT:-90}"
THRESHOLD=$(jq -r '.env.CLAUDE_AUTOCOMPACT_PCT_OVERRIDE // "92"' "$HOME/.claude/settings.json" 2>/dev/null)

marker() { printf '%s/%s' "$DIR" "$1"; }

# An owner policy number, or the fallback when the key is unset or unknown.
pol_num() {
  local v; v=$(bash "${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}" get "$1" 2>/dev/null)
  [[ "$v" =~ ^[0-9]+$ ]] && echo "$v" || echo "$2"
}

# Why a daytime compaction should be refused, or nothing. By day an opt-in lasts a
# set number of compactions or owner turns, whichever comes first; nights are free.
# The night has two hours of its own, set on Switchboard's Keep-warm tab.
is_night() {
  local hour from to
  hour=$((10#${COMPACT_GATE_HOUR:-$(date +%H)}))
  from=$(pol_num compact_gate.night_from_hour 23); to=$(pol_num compact_gate.night_to_hour 11)
  if (( from == to )); then return 0
  elif (( from > to )); then (( hour >= from || hour < to ))
  else (( hour >= from && hour < to ))
  fi
}

day_cap() { # sid agent own-transcript
  is_night && return 0
  local max_c max_t done turns since
  max_c=$(pol_num compact_gate.day_max_compactions 3); max_t=$(pol_num compact_gate.day_max_turns 20)
  # Daytime compactions this opt-in has already allowed: `allowed` lines marked day after its last `on`.
  done=$(jq -rs --arg s "$1" --arg a "$2" '[.[] | select(.sid == $s and (.ev == "on" or (.agent // "") == $a))] | (map(.ev) | rindex("on")) as $i
           | if $i == null then 0 else (.[$i:] | map(select(.ev == "allowed" and .day == "1")) | length) end' "$LOG" 2>/dev/null)
  if (( max_c > 0 && ${done:-0} >= max_c )); then
    echo "$done compactions already by day since the opt-in (cap $max_c)"; return 0
  fi
  if (( max_t > 0 )) && [[ -r "$3" ]]; then
    since=$(date -u -r "$(marker "$1")" +%FT%TZ)
    # A long session's transcript passes a gigabyte, so only the owner's own lines are parsed.
    turns=$(LC_ALL=C grep -aE '"kind": ?"human"' "$3" | jq -r --arg since "$since" 'select(.type == "user" and (.origin.kind? == "human") and (.isMeta | not)
              and (.isSidechain | not) and ((.timestamp // "")[0:19] >= $since[0:19])) | 1' 2>/dev/null | wc -l | tr -d ' ')
    if (( ${turns:-0} >= max_t )); then
      echo "$turns owner turns by day since the opt-in (cap $max_t)"; return 0
    fi
  fi
  return 0
}

# Context used by the main agent, in percent, from the statusline's per-process
# reading (it stores percent LEFT). Empty when there is no reading.
ctx_pct() {
  local f="${COMPACT_GATE_CTX:-/tmp/claude-ctx-${CLAUDE_PID:-$PPID}}"
  [[ -r "$f" ]] && awk '{ printf "%d", 100 - $1 }' "$f" 2>/dev/null
}

# The same from an agent's own transcript: the size of its last answered request.
# A context past 200k can only be the 1M window; below that, a compaction is not
# asked for unless the window is the small one.
transcript_pct() { # transcript
  [[ -r "$1" ]] || return 0
  tail -c 8000000 "$1" | LC_ALL=C grep -a '"usage"' | jq -Rrn 'last(inputs | fromjson? | select(.type == "assistant" and (.isApiErrorMessage | not)) | .message.usage
      | (.input_tokens // 0) + (.cache_read_input_tokens // 0) + (.cache_creation_input_tokens // 0) | select(. > 0)) // empty
      | . * 100 / (if . > 200000 then 1000000 else 200000 end) | floor' 2>/dev/null
}

log() { # event sid [key value]...
  mkdir -p "$(dirname "$LOG")"
  local ev="$1" sid="$2"; shift 2
  jq -cn --arg ev "$ev" --arg sid "$sid" --arg ts "$(date -u +%FT%TZ)" --arg ctx "${ASKER_PCT:-$(ctx_pct)}" \
    --args '{ts:$ts, ev:$ev, sid:$sid, ctx_pct:($ctx|tonumber? // null)}
            + ($ARGS.positional as $p | [range(0; $p|length; 2) | {($p[.]): $p[.+1]}] | add // {})' "$@" >> "$LOG" 2>/dev/null
}

case "${1:-}" in
  hook)
    input=$(cat 2>/dev/null)
    trigger=$(printf '%s' "$input" | jq -r '.trigger // empty' 2>/dev/null)
    sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
    tp=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
    agent=$(printf '%s' "$input" | jq -r '.agent_id // empty' 2>/dev/null)
    if [[ -n "$agent" ]]; then
      # transcript_path names the parent's file for a helper too; its own sits beside it.
      tp="${tp%.jsonl}/subagents/agent-$agent.jsonl"; pct=$(transcript_pct "$tp")
    else
      pct=$(ctx_pct); [[ -n "$pct" ]] || pct=$(transcript_pct "$tp")
    fi
    ASKER_PCT="$pct"
    if [[ "$trigger" != "auto" ]]; then log manual "$sid" agent "$agent" transcript "$tp"; exit 0; fi
    if [[ -f "$MUTE" ]]; then log allowed "$sid" agent "$agent" why mute transcript "$tp"; exit 0; fi
    if is_night; then day=0; else day=1; fi
    if [[ -n "$pct" && "$pct" -ge "$FULL_AT" ]]; then log allowed "$sid" agent "$agent" why full day "$day" transcript "$tp"; exit 0; fi
    if [[ -n "$sid" && -f "$(marker "$sid")" ]]; then
      capped=$(day_cap "$sid" "$agent" "$tp")
      if [[ -n "$capped" ]]; then
        log refused "$sid" agent "$agent" why day-cap detail "$capped" transcript "$tp"
        echo "Auto-compaction refused: $capped. Finish the current step, then offer the owner /core-dump. Nights are not capped, and at ${FULL_AT}% full it compacts anyway." >&2
        exit 2
      fi
      log allowed "$sid" agent "$agent" why opted-in day "$day" transcript "$tp"; exit 0
    fi
    log refused "$sid" agent "$agent" transcript "$tp"
    echo "Auto-compaction refused: this session was not told to keep going through compaction. At ${FULL_AT}% full it compacts anyway. Until then, run /compact yourself, or tell the agent to keep going (it runs compact-gate.sh on)." >&2
    exit 2
    ;;
  on|off|status)
    sid="${CLAUDE_CODE_SESSION_ID:-}"
    [[ -n "$sid" ]] || { echo "compact-gate: no CLAUDE_CODE_SESSION_ID; run this from inside a Claude session" >&2; exit 1; }
    case "$1" in
      on)
        mkdir -p "$DIR"; touch "$(marker "$sid")"; log on "$sid"
        pct=$(ctx_pct)
        echo "auto-compaction allowed for ${sid:0:8} (compacts at ${THRESHOLD}% context; now ${pct:-?}%)"
        if [[ -n "$pct" && "$pct" -ge "$THRESHOLD" ]]; then
          echo "Already past the threshold: compaction runs at the next model call, mid-task."
        fi
        echo "By day this lasts $(pol_num compact_gate.day_max_compactions 3) compactions or $(pol_num compact_gate.day_max_turns 20) owner turns (0 = no cap), counted for each agent by itself; nights are not capped, and at ${FULL_AT}% full it always compacts."
        echo "Before it runs, make the Task list and session notes current; the summary carries them."
        ;;
      off) trash "$(marker "$sid")" 2>/dev/null; log off "$sid"; echo "auto-compaction refused for ${sid:0:8}" ;;
      status) [[ -f "$(marker "$sid")" ]] && echo "allowed" || echo "refused" ;;
    esac
    ;;
  report)
    [[ -s "$LOG" ]] || { echo "no compaction events yet ($LOG)"; exit 0; }
    jq -rs 'group_by(.ev) | map("\(.[0].ev): \(length)  ctx% median \((map(.ctx_pct // empty) | sort | if length > 0 then .[length/2|floor] else "-" end))") | .[]' "$LOG"
    ;;
  *)
    sed -n '2,17p' "$0"
    exit 1
    ;;
esac

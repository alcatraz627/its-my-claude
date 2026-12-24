#!/usr/bin/env bash
# Checks the compaction gate: owner /compact passes, auto is refused unless the
# session opted in or the machine-wide mute is set.
set -u
G="$(dirname "$0")/compact-gate.sh"
SB=$(mktemp -d /private/tmp/claude-501/compact-gate-XXXX)
export COMPACT_GATE_DIR="$SB/through" COMPACT_GATE_MUTE="$SB/mute" COMPACT_GATE_LOG="$SB/events.jsonl"
pass=0; fail=0
check() { # name expected-exit trigger sid
  jq -cn --arg t "$3" --arg s "$4" '{trigger:$t,session_id:$s}' | bash "$G" hook 2>/dev/null
  local got=$?
  if [[ $got == "$2" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $1: want $2 got $got"; fi
}
check "manual passes" 0 manual s1
check "auto refused" 2 auto s1
CLAUDE_CODE_SESSION_ID=s1 bash "$G" on >/dev/null
check "auto after on" 0 auto s1
check "other session still refused" 2 auto s2
CLAUDE_CODE_SESSION_ID=s1 bash "$G" off >/dev/null
check "auto after off" 2 auto s1
touch "$SB/mute"
check "auto with mute" 0 auto s2
evs=$(jq -r '.ev' "$SB/events.jsonl" | tr '\n' ' ')
if [[ "$evs" == "manual refused on allowed refused off refused allowed " ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL log order: $evs"; fi

# Daytime caps: a stand-in policy gives night 23 to 11, 2 compactions, 3 owner turns.
rm -f "$SB/mute"
printf '#!/bin/bash\ncase "$2" in compact_gate.night_from_hour) echo 23;; compact_gate.night_to_hour) echo 11;; compact_gate.day_max_compactions) echo 2;; compact_gate.day_max_turns) echo 3;; *) exit 3;; esac\n' > "$SB/pol.sh"
export POL_SH="$SB/pol.sh"
CLAUDE_CODE_SESSION_ID=s3 bash "$G" on >/dev/null
export COMPACT_GATE_HOUR=14
check "first day compaction passes" 0 auto s3
check "second day compaction passes" 0 auto s3
check "third day compaction is refused" 2 auto s3
COMPACT_GATE_HOUR=02 check "the same chain at night passes" 0 auto s3
CLAUDE_CODE_SESSION_ID=s5 bash "$G" on >/dev/null
COMPACT_GATE_HOUR=01 check "night compaction one" 0 auto s5
COMPACT_GATE_HOUR=03 check "night compaction two" 0 auto s5
check "night compactions do not use up the daytime cap" 0 auto s5
CLAUDE_CODE_SESSION_ID=s3 bash "$G" on >/dev/null
check "a fresh opt-in starts a new count" 0 auto s3
CLAUDE_CODE_SESSION_ID=s4 bash "$G" on >/dev/null
sleep 1
for n in 1 2 3; do jq -cn --arg t "$(date -u +%FT%TZ)" '{type:"user",origin:{kind:"human"},timestamp:$t,message:{content:"go"}}' >> "$SB/t4.jsonl"; done
jq -cn --arg t "$(date -u +%FT%TZ)" '{type:"user",isMeta:true,timestamp:$t,message:{content:"Stop hook feedback"}}' >> "$SB/t4.jsonl"
jq -cn --arg tp "$SB/t4.jsonl" '{trigger:"auto",session_id:"s4",transcript_path:$tp}' | bash "$G" hook 2>/dev/null
got=$?
if [[ $got == 2 ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL three owner turns by day hit the turn cap: want 2 got $got"; fi
unset COMPACT_GATE_HOUR POL_SH
trash "$SB"
echo "$pass passed, $fail failed"
[[ $fail == 0 ]]

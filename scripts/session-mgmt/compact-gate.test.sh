#!/usr/bin/env bash
# Checks the compaction gate: owner /compact passes, auto is refused unless the
# session opted in, is nearly full, or the machine-wide mute is set.
set -u
G="$(dirname "$0")/compact-gate.sh"
SB=$(mktemp -d /private/tmp/claude-501/compact-gate-XXXX)
export COMPACT_GATE_DIR="$SB/through" COMPACT_GATE_MUTE="$SB/mute" COMPACT_GATE_LOG="$SB/events.jsonl" COMPACT_GATE_CTX="$SB/ctx"
echo 28 > "$SB/ctx"   # percent left, as the statusline writes it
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

# Helpers share their parent's session id. Each has its own transcript beside the parent's.
mkdir -p "$SB/p/subagents"; : > "$SB/p.jsonl"
uses() { # agent tokens
  jq -cn --argjson n "$2" '{type:"assistant",message:{usage:{input_tokens:5,cache_read_input_tokens:($n-5)}}}' >> "$SB/p/subagents/agent-$1.jsonl"
  jq -cn '{type:"assistant",isApiErrorMessage:true,message:{usage:{input_tokens:0}}}' >> "$SB/p/subagents/agent-$1.jsonl"
}
ask() { # name expected-exit sid agent
  jq -cn --arg s "$3" --arg a "$4" --arg tp "$SB/p.jsonl" '{trigger:"auto",session_id:$s,transcript_path:$tp} + (if $a == "" then {} else {agent_id:$a} end)' | bash "$G" hook 2>/dev/null
  local got=$?
  if [[ $got == "$2" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL $1: want $2 got $got"; fi
}
uses ab 700000; uses ac 700000; uses ad 899000; uses ae 900001; uses af 150000; uses ag 181000
CLAUDE_CODE_SESSION_ID=s6 bash "$G" on >/dev/null
ask "a helper's first" 0 s6 ab
ask "a helper's second" 0 s6 ab
ask "a helper has a cap of its own" 2 s6 ab
ask "another helper starts from nothing" 0 s6 ac
ask "and so does their parent" 0 s6 ""
ask "the parent's second" 0 s6 ""
ask "the parent's cap still holds" 2 s6 ""
ask "not opted in, a helper below the line is refused" 2 s7 ad
ask "a full helper always compacts" 0 s7 ae
ask "a small window below the line is refused" 2 s7 af
ask "a full small window compacts" 0 s7 ag
echo 11 > "$SB/ctx"; ask "89% full is refused at the cap" 2 s6 ""
echo 10 > "$SB/ctx"; ask "90% full compacts past the cap" 0 s6 ""
ask "and without an opt-in" 0 s7 ""
ask "a full parent does not open the way for its helper" 2 s7 ad
got=$(jq -r 'select(.agent == "ae") | "\(.ctx_pct) \(.why)"' "$SB/events.jsonl")
if [[ "$got" == "90 full" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL the log holds the helper's own size: $got"; fi
unset COMPACT_GATE_HOUR POL_SH
trash "$SB"
echo "$pass passed, $fail failed"
[[ $fail == 0 ]]

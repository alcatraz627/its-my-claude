#!/usr/bin/env bash
# 25-weekly-usage.test.sh: fires once per 45m when the weekly window is >80%,
# re-fires on the first prompt after a /clear, and below the threshold leaves
# no state, no log row, and no output at all.
set -uo pipefail
pass=0; fail=0
ok(){ pass=$((pass+1)); echo "  ok    $1"; }; ko(){ fail=$((fail+1)); echo "  FAIL  $1"; }
# Sandbox HOME (same shape as 37-goal-standing.test.sh): the hinter's mute file and
# its telemetry log are HOME-relative, so a run against the real HOME flipped a
# machine-wide mute and wrote ~9,000 fake rows into logs/weekly-usage-hint.jsonl.
T=$(mktemp -d); REAL="$HOME"; export HOME="$T"; mkdir -p "$HOME/.claude/logs" "$HOME/.claude/scripts/hooks" "$HOME/.claude/hinters"
cp /Users/alcatraz627/.claude/scripts/hooks/hook-common.sh "$HOME/.claude/scripts/hooks/"
cp /Users/alcatraz627/.claude/hinters/25-weekly-usage.sh "$HOME/.claude/hinters/"; H="$HOME/.claude/hinters/25-weekly-usage.sh"
cp /Users/alcatraz627/.claude/scripts/policy.sh "$HOME/.claude/scripts/"
: > "$HOME/.claude/logs/weekly-usage-hint.jsonl"   # empty log, so the +2 check below starts from a real zero
export CLAUDE_HINT_SID=t25weekly; ST=/tmp/claude-weeklyhint-t25weekl
SEN=/tmp/claude-clear-reset-t25weekl
trash "$ST" "$SEN" 2>/dev/null || true
echo '{"week":{"pct":85},"5h":{"pct":20}}' > "$T/hot.json"
echo '{"week":{"pct":72},"5h":{"pct":95}}' > "$T/cool.json"   # week cool, 5h hot
echo '{"week":{"pct":72},"5h":{"pct":40}}' > "$T/calm.json"
echo '{"week":{"pct":95},"5h":{"pct":20}}' > "$T/strong.json"
# The switches default to on; each case below that needs one off says so.
export WEEKLY_HINT_WATCH_7D=on WEEKLY_HINT_WATCH_5H=off
LOG="$HOME/.claude/logs/weekly-usage-hint.jsonl"; lines_before=$(wc -l < "$LOG" 2>/dev/null || echo 0)
run(){ printf '%s' "$2" | WEEKLY_HINT_LIMITS="$1" bash "$H"; }

[ -x "$H" ] && ok "hinter carries the x bit" || ko "not executable"
run "$T/hot.json" "first real prompt" | rg -q "weekly-usage" && ok "over 80: first prompt fires" || ko "first prompt silent"
[ -z "$(run "$T/hot.json" "second prompt")" ] && ok "45m window suppresses the second" || ko "cadence broken"
run "$T/strong.json" "a prompt after the week climbed" | rg -q "STRONG" && ok "reaching Danger speaks inside the 45m window" || ko "Danger waited out the window"
[ -z "$(run "$T/hot.json" "a prompt after it fell back")" ] && ok "falling back a tier is quiet" || ko "a lower tier fired"
sleep 1; touch "$SEN"   # sentinel must be strictly newer than the cooldown file
run "$T/hot.json" "first prompt after /clear" | rg -q "weekly-usage" && ok "post-/clear first prompt re-fires (so the fresh context knows)" || ko "post-clear stayed suppressed"
[ -z "$(run "$T/hot.json" "next prompt after that")" ] && ok "clear-reset is one-shot, cadence resumes" || ko "sentinel keeps re-firing"
trash "$ST" "$SEN" 2>/dev/null || true
[ -z "$(run "$T/hot.json" "Wake check. Two steps, in this order.")" ] && ok "wake cron payload: quiet" || ko "wake payload fired"
[ -z "$(run "$T/hot.json" "Warden 3h check-in (docs-skill duty). Review...")" ] && ok "warden check-in payload: quiet" || ko "check-in payload fired"
[ -z "$(run "$T/hot.json" "<system-reminder>x")" ] && ok "machine turn: quiet" || ko "machine turn fired"
trash "$ST" 2>/dev/null || true
[ -z "$(run "$T/cool.json" "a real prompt")" ] && ok "week under 80, 5h switched off: silent even with 5h at 95" || ko "under-threshold fired"
[ ! -f "$ST" ] && ok "silent case: no state file written (model not bothered, no slot spent)" || ko "state written below threshold"
WEEKLY_HINT_WATCH_5H=on run "$T/cool.json" "a real prompt" | rg -q "usage · 5h · STRONG" && ok "5h switched on: a 95% 5h window warns" || ko "5h on stayed silent"
trash "$ST" 2>/dev/null || true
[ -z "$(WEEKLY_HINT_WATCH_5H=on run "$T/calm.json" "a real prompt")" ] && ok "5h on but at 40%: silent" || ko "calm 5h fired"
[ -z "$(WEEKLY_HINT_WATCH_7D=off run "$T/strong.json" "a real prompt")" ] && ok "weekly switched off: a 95% week is silent" || ko "weekly off still fired"
trash "$ST" 2>/dev/null || true
run "$T/strong.json" "a real prompt" | rg -q "that is the go: state the cost in one line and proceed" && ok "STRONG text says a request for the work is the go" || ko "STRONG text lacks the go rule"
trash "$ST" 2>/dev/null || true
touch "$HOME/.claude/.no-weekly-usage-hint"
[ -z "$(run "$T/hot.json" "a real prompt")" ] && ok "mute honoured" || ko "mute ignored"
trash "$HOME/.claude/.no-weekly-usage-hint"
touch -t 202601010000 "$T/hot.json"
trash "$ST" 2>/dev/null || true
[ -z "$(run "$T/hot.json" "a real prompt")" ] && ok "stale limits file: silent (no reading is not a hot reading)" || ko "stale file fired"
lines_after=$(wc -l < "$LOG" 2>/dev/null || echo 0)
[ $(( lines_after - lines_before )) -eq 5 ] && ok "exactly the 5 real fires reached the telemetry log" || ko "log rows: expected +5, got +$(( lines_after - lines_before ))"
export HOME="$REAL"; trash "$ST" "$SEN" "$T" 2>/dev/null || true
echo "---- pass=$pass fail=$fail"; [ $fail -eq 0 ]

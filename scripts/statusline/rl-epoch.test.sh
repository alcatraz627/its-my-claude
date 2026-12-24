#!/usr/bin/env bash
# _rl_to_epoch: an unknown reset time must not masquerade as the freshest one.
#
# Claude Code sends resets_at=9999999999 when it doesn't know when the window
# resets. The rate-limit freshness merge picks whichever source has the LATER
# resets_at, so a sentinel taken literally (year 2286) wins every merge forever
# and pins a stale local value over a fresher cached one. Unknown must read as 0.
#
# Extracts the function from statusline.sh and exercises it directly: the script
# itself expects a full Claude Code stdin payload and can't be run bare.

set -uo pipefail
SL="${1:-$HOME/.claude/scripts/statusline/statusline.sh}"

# pull just the function under test
eval "$(sed -n '/^_rl_to_epoch() {/,/^}/p' "$SL")"
type _rl_to_epoch >/dev/null 2>&1 || { echo "could not extract _rl_to_epoch from $SL"; exit 1; }

PASS=0; FAIL=0
ok()  { printf '  \033[32mPASS\033[0m %s\n' "$1"; PASS=$((PASS+1)); }
bad() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; FAIL=$((FAIL+1)); }
check() { # label, input, expected
  local got; got=$(_rl_to_epoch "$2")
  [ "$got" = "$3" ] && ok "$1 (-> $got)" || bad "$1: got '$got', want '$3'"
}

NOW=$(date +%s)

echo "== the sentinel must read as unknown =="
check "9999999999 (Claude Code's 'I don't know')" "9999999999" "0"

echo
echo "== real values must survive untouched =="
check "a real epoch 1h out" "$((NOW + 3600))" "$((NOW + 3600))"
check "a real epoch in the past" "$((NOW - 3600))" "$((NOW - 3600))"
check "the live weekly reset from .limits.json" "1784566800" "1784566800"

echo
echo "== unknown / malformed =="
check "empty" "" "0"
check "null" "null" "0"
check "garbage" "not-a-time" "0"

echo
echo "== the boundary (14 days) =="
check "13 days out: plausible, keep" "$((NOW + 13*86400))" "$((NOW + 13*86400))"
check "15 days out: implausible, unknown" "$((NOW + 15*86400))" "0"

echo
echo "== the merge consequence: sentinel must NOT beat a real timestamp =="
real=$(_rl_to_epoch "$((NOW + 3600))")
sent=$(_rl_to_epoch "9999999999")
if (( sent > real )); then
  bad "sentinel still wins the freshness merge (sent=$sent > real=$real)"
else
  ok "a real timestamp beats the sentinel (real=$real > sent=$sent)"
fi

echo
echo "== the merge itself, not just the function =="
# Everything above calls _rl_to_epoch directly, so it stays green even on a
# statusline whose merge never calls it (skeptical review, 2026-07-17). This drives
# the real script: stdin carries the SENTINEL, the cache carries a REAL timestamp.
# Pre-fix, the sentinel parsed to year 2286, won "later resets_at is fresher", and
# the stale stdin value pinned itself. The cached reading must win.
T=$(mktemp -d); mkdir -p "$T/.claude/widgets"
REAL=$((NOW + 3600))
printf '{"5h":{"pct":11},"week":{"pct":22},"resets_at":"%s","resets_at_weekly":"%s"}' "$REAL" "$REAL" \
  > "$T/.claude/widgets/.limits.json"
payload=$(jq -nc --arg cwd "$T" '{
  session_id:"aaaabbbb-1111-2222-3333-444455556666",
  model:{display_name:"Test"}, workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
  rate_limits:{ five_hour:{used_percentage:99, resets_at:"9999999999"},
                seven_day:{used_percentage:88, resets_at:"9999999999"} }}')
printf '%s' "$payload" > "$T/payload.json"
out=$(PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' 2>/dev/null)
clean=$(printf '%s' "$out" | sed 's/\x1b\[[0-9;]*m//g')
if printf '%s' "$clean" | rg -q 'wk 22%'; then
  ok "merge took the cached 22% over the sentinel-stamped 88%"
elif printf '%s' "$clean" | rg -q 'wk 88%'; then
  bad "merge kept the stale 88%: the sentinel still wins"
else
  bad "could not read a 7d pct from the render (got: $(printf '%s' "$clean" | tr '\n' ' ' | cut -c1-90))"
fi
if printf '%s' "$clean" | rg -q '[0-9]{5,}h'; then
  bad "an absurd countdown rendered: the sentinel reached the display"
else
  ok "no year-2286 countdown in the render"
fi
rm -rf "$T"

echo "== a higher cached value must not ratchet forever =="
# 2026-10-21: the weekly counter restarted under an unchanged resets_at. "Higher
# wins" then held 81% in the cache for 14 hours while every session read 16%.
# A higher cached value now wins only while a session confirmed it recently.
render_week() { # cached_pct cached_src_age_s own_pct -> the week pct written back to the cache
  local T R
  T=$(mktemp -d); mkdir -p "$T/.claude/widgets"; R=$((NOW + 86400))
  printf '{"5h":{"pct":10,"src_at":%s},"week":{"pct":%s,"src_at":%s},"resets_at":"%s","resets_at_weekly":"%s"}' \
    "$NOW" "$1" "$((NOW - $2))" "$((NOW + 3600))" "$R" > "$T/.claude/widgets/.limits.json"
  jq -nc --arg cwd "$T" --argjson own "$3" --arg r5 "$((NOW + 3600))" --arg r7 "$R" '{
    session_id:"aaaabbbb-1111-2222-3333-444455556666", model:{display_name:"Test"},
    workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
    rate_limits:{ five_hour:{used_percentage:10, resets_at:$r5}, seven_day:{used_percentage:$own, resets_at:$r7} }}' \
    > "$T/payload.json"
  PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' >/dev/null 2>&1
  jq -r '.week.pct' "$T/.claude/widgets/.limits.json"
  rm -rf "$T"
}
got=$(render_week 81 3600 16)
[ "$got" = "16" ] && ok "an unconfirmed 81% gives way to a session reading 16% (-> $got)" \
                  || bad "an unconfirmed 81% gives way to a session reading 16%: got '$got'"
got=$(render_week 81 60 79)
[ "$got" = "81" ] && ok "a recently confirmed 81% still beats a stale session's 79% (-> $got)" \
                  || bad "a recently confirmed 81% still beats a stale session's 79%: got '$got'"

echo "== a later cached reset must not beat a live reading when it is old =="
# 2026-10-23: a 27-hour-old 2% with a later resets_at beat every session's live 47%.
render_week_later() { # cached_pct cached_src_age_s own_pct -> week pct written back
  local T R
  T=$(mktemp -d); mkdir -p "$T/.claude/widgets"; R=$((NOW + 86400))
  printf '{"5h":{"pct":10,"src_at":%s},"week":{"pct":%s,"src_at":%s},"resets_at":"%s","resets_at_weekly":"%s"}' \
    "$NOW" "$1" "$((NOW - $2))" "$((NOW + 3600))" "$((R + 2*86400))" > "$T/.claude/widgets/.limits.json"
  jq -nc --arg cwd "$T" --argjson own "$3" --arg r5 "$((NOW + 3600))" --arg r7 "$R" '{
    session_id:"aaaabbbb-1111-2222-3333-444455556666", model:{display_name:"Test"},
    workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
    rate_limits:{ five_hour:{used_percentage:10, resets_at:$r5}, seven_day:{used_percentage:$own, resets_at:$r7} }}' \
    > "$T/payload.json"
  PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' >/dev/null 2>&1
  jq -r '.week.pct' "$T/.claude/widgets/.limits.json"
  rm -rf "$T"
}
got=$(render_week_later 2 97200 47)
[ "$got" = "47" ] && ok "a day-old 2% with a later reset gives way to a live 47% (-> $got)" \
                  || bad "a day-old 2% with a later reset gives way to a live 47%: got '$got'"
got=$(render_week_later 3 60 90)
[ "$got" = "3" ] && ok "a freshly confirmed reading from a newer window still wins (-> $got)" \
                 || bad "a freshly confirmed reading from a newer window still wins: got '$got'"

echo "== a plan with no 5h window writes no 5h figure =="
# 2026-12-01: the Max x10 plan sends seven_day only. The merge kept writing back a
# 5h figure from the day before, its reset 16 hours past, and the weekly reading
# only reached the file because that dead 5h figure kept the write switched on.
render_no5h() { # cached_5h_reset_offset_s -> "<5h key or none> <week pct> <render has 5h chip: yes|no>"
  local T R out clean
  T=$(mktemp -d); mkdir -p "$T/.claude/widgets"; R=$((NOW + 86400))
  printf '{"5h":{"pct":2,"src_at":%s},"week":{"pct":40,"src_at":%s},"resets_at":"%s","resets_at_weekly":"%s"}' \
    "$((NOW - 76000))" "$((NOW - 76000))" "$((NOW + $1))" "$R" > "$T/.claude/widgets/.limits.json"
  jq -nc --arg cwd "$T" --arg r7 "$R" '{
    session_id:"aaaabbbb-1111-2222-3333-444455556666", model:{display_name:"Test"},
    workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
    rate_limits:{ seven_day:{used_percentage:50, resets_at:$r7} }}' > "$T/payload.json"
  out=$(PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' 2>/dev/null)
  clean=$(printf '%s' "$out" | sed 's/\x1b\[[0-9;]*m//g')
  printf '%s %s %s\n' "$(jq -r 'if has("5h") then "5h" else "none" end' "$T/.claude/widgets/.limits.json")" \
    "$(jq -r '.week.pct' "$T/.claude/widgets/.limits.json")" \
    "$(printf '%s' "$clean" | rg -q '5h [0-9]+%' && echo yes || echo no)"
  rm -rf "$T"
}
got=$(render_no5h -58000)
[ "$got" = "none 50 no" ] && ok "a dead cached 5h figure is dropped and the week is still written (-> $got)" \
                         || bad "a dead cached 5h figure is dropped and the week is still written: got '$got'"
got=$(render_no5h 3600)
[ "$got" = "none 50 no" ] && ok "a live cached 5h figure from another plan is not carried over (-> $got)" \
                         || bad "a live cached 5h figure from another plan is not carried over: got '$got'"

echo "== a session that stopped refetching must not hold the weekly figure up =="
# 2026-12-03: the weekly counter restarted under an unchanged resets_at. Five long-running
# sessions kept their pre-restart 73-98%, each render rewrote that figure as freshly read, and
# the limits file said 98% while live sessions read 20% (the Switchboard showed whichever
# session rendered last).
render_frozen() { # cached_pct own_pct seen_age_s|none [cached_seen_age_s cached_src_age_s] -> "<limits week pct> <raw seven_day pct>"
  local T R
  T=$(mktemp -d); mkdir -p "$T/.claude/widgets"; R=$((NOW + 86400))
  printf '{"week":{"pct":%s,"src_at":%s%s},"resets_at_weekly":"%s"}' "$1" "$((NOW - ${5:-30}))" "${4:+,\"seen_at\":$((NOW - ${4:-0}))}" "$R" > "$T/.claude/widgets/.limits.json"
  if [ "$3" != none ]; then
    mkdir -p "$T/.claude/widgets/.rl-seen"; printf '%s %s\n' "$2" "$((NOW - $3))" > "$T/.claude/widgets/.rl-seen/aaaabbbb"
  fi
  jq -nc --arg cwd "$T" --argjson own "$2" --arg r7 "$R" '{
    session_id:"aaaabbbb-1111-2222-3333-444455556666", model:{display_name:"Test"},
    workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
    rate_limits:{ seven_day:{used_percentage:$own, resets_at:$r7} }}' > "$T/payload.json"
  PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' >/dev/null 2>&1
  printf '%s %s\n' "$(jq -r '.week.pct' "$T/.claude/widgets/.limits.json")" \
    "$(jq -r '.seven_day.used_percentage' "$T/.claude/widgets/.rate-limits-raw.json")"
  rm -rf "$T"
}
got=$(render_frozen 20 98 7200)
[ "$got" = "20 20" ] && ok "a reading frozen for 2h does not overwrite a fresh lower one, in either file (-> $got)" \
                     || bad "a reading frozen for 2h does not overwrite a fresh lower one, in either file: got '$got'"
got=$(render_frozen 20 98 60)
[ "$got" = "98 98" ] && ok "a reading that moved a minute ago still counts (-> $got)" \
                     || bad "a reading that moved a minute ago still counts: got '$got'"
got=$(render_frozen 20 98 none)
[ "$got" = "98 98" ] && ok "a session's first render still counts (-> $got)" \
                     || bad "a session's first render still counts: got '$got'"
got=$(render_frozen 98 20 7200)
[ "$got" = "98 98" ] && ok "a frozen LOWER reading still gives way to a fresh higher cache, and the raw file agrees (-> $got)" \
                     || bad "a frozen LOWER reading still gives way to a fresh higher cache, and the raw file agrees: got '$got'"

# 2026-12-24: the counter restarted once more, 98% down to 2%, under an unchanged resets_at. The cached 98%
# went unconfirmed, a session stuck on 34% for a day took its place, and then confirmed itself for hours.
got=$(render_frozen 98 34 86400 4000 4000)
[ "$got" = "98 98" ] && ok "a stuck reading does not take the place of an unconfirmed one (-> $got)" \
                     || bad "a stuck reading does not take the place of an unconfirmed one: got '$got'"
got=$(render_frozen 34 2 2400 86400 1)
[ "$got" = "2 2" ] && ok "a restarted week beats a number stuck since before it, however often that is rewritten (-> $got)" \
                   || bad "a restarted week beats a number stuck since before it, however often that is rewritten: got '$got'"
got=$(render_frozen 2 34 86400 2400 1)
[ "$got" = "2 2" ] && ok "and the stuck session cannot put its number back (-> $got)" \
                   || bad "and the stuck session cannot put its number back: got '$got'"
got=$(render_frozen 61 60 60 7200 60)
[ "$got" = "61 61" ] && ok "a session one point behind is not a restart (-> $got)" \
                     || bad "a session one point behind is not a restart: got '$got'"

echo "== nobody can read the limits half-written =="
# 2026-12-16: a session frozen at 20% read the file in the instant another had emptied it, wrote its 20%
# over a live 62%, and the owner's 65% cap went blind. A file replaced whole leaves the old one intact,
# which a second name for the old file shows.
whole() { # -> "<.limits.json kept|torn> <raw kept|torn> <files left behind>"
  local T R a b
  T=$(mktemp -d); mkdir -p "$T/.claude/widgets"; R=$((NOW + 86400))
  printf '{"week":{"pct":61,"src_at":%s},"resets_at_weekly":"%s"}' "$((NOW - 30))" "$R" > "$T/.claude/widgets/.limits.json"
  printf 'before' > "$T/.claude/widgets/.rate-limits-raw.json"
  ln "$T/.claude/widgets/.limits.json" "$T/old"; ln "$T/.claude/widgets/.rate-limits-raw.json" "$T/oldraw"
  jq -nc --arg cwd "$T" --arg r7 "$R" '{
    session_id:"aaaabbbb-1111-2222-3333-444455556666", model:{display_name:"Test"},
    workspace:{current_dir:$cwd}, transcript_path:"/dev/null",
    rate_limits:{ seven_day:{used_percentage:62, resets_at:$r7} }}' > "$T/payload.json"
  PJ="$T/payload.json" SL="$SL" HOME="$T" perl -e 'my $p=fork; if($p==0){setpgrp(0,0); open(STDIN,"<",$ENV{PJ}); exec("bash",$ENV{SL}) or exit 127}
               local $SIG{ALRM}=sub{kill "KILL",-$p; exit 9}; alarm 25; waitpid($p,0); exit($?>>8)' >/dev/null 2>&1
  [ "$(jq -r '.week.pct' "$T/old")" = 61 ] && [ "$(jq -r '.week.pct' "$T/.claude/widgets/.limits.json")" = 62 ] && a=kept || a=torn
  [ "$(cat "$T/oldraw")" = before ] && [ "$(jq -r '.seven_day.used_percentage' "$T/.claude/widgets/.rate-limits-raw.json")" = 62 ] && b=kept || b=torn
  printf '%s %s %s\n' "$a" "$b" "$(ls -A "$T/.claude/widgets" | rg -c 'new$' || echo 0)"
  rm -rf "$T"
}
got=$(whole)
[ "$got" = "kept kept 0" ] && ok "both files are replaced whole and nothing is left behind (-> $got)" \
                           || bad "both files are replaced whole and nothing is left behind: got '$got'"

echo
printf 'passed %d, failed %d\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]

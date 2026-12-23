#!/usr/bin/env bash
# lifecycle: tune-able hook (owner 2026-09-18); the mechanical guards carry no such header
# instrument: self (owner go within 45m)
# review-by: 2026-10-16
# retire-if: owner overrides every fire for two weeks
# 25-weekly-usage.sh: UserPromptSubmit hinter: cost-confirm big actions when
# the WEEKLY usage window runs hot (owner ruling 2026-08-21).
#
# Arms when policy.sh says a window is past its warning line (the week, and the 5h window on
# plans that have one), so the owner's Warn at and Danger at are the only numbers. Each window
# can be switched off in Switchboard (ops.usage_watch_7d / _5h).
# Fires at most once per 45 minutes per session, and again when a window climbs a tier inside
# that time, because the ask changes at Danger; the injected text carries the
# press-on rule, so one owner "go" holds until the next fire, and a request that
# names the work counts as that go.
# Fires append to logs/weekly-usage-hint.jsonl for the week-1 validation review.
# Mute: touch ~/.claude/.no-weekly-usage-hint
set -uo pipefail
PROMPT=$(cat 2>/dev/null || echo "")
[ -f "$HOME/.claude/.no-weekly-usage-hint" ] && exit 0
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null; hook_snoozed weekly-usage && exit 0
SID="${CLAUDE_HINT_SID:-${CLAUDE_CODE_SESSION_ID:-}}"; [ -n "$SID" ] || exit 0
case "$PROMPT" in "<system-reminder>"*|"<command-name>"*|"<local-command"*|"Caveat:"*|"Base directory for this skill:"*|"Stop hook feedback:"*|"<task-notification>"*|"Another Claude session sent"*|"Wake check."*|"Warden 3h check-in"*) exit 0;; esac

LIMITS="${WEEKLY_HINT_LIMITS:-$HOME/.claude/widgets/.limits.json}"
[ -f "$LIMITS" ] || exit 0
age=$(( $(date +%s) - $(stat -f %m "$LIMITS" 2>/dev/null || echo 0) ))
[ "$age" -gt 1800 ] && exit 0
wk=$(jq -r '(.week.pct | tonumber? | floor) // empty' "$LIMITS" 2>/dev/null)
h5=$(jq -r '(.["5h"].pct | tonumber? | floor) // empty' "$LIMITS" 2>/dev/null)
# A 5h reading whose own reset is past describes a window that is over.
at=$(jq -r '(.resets_at | tonumber? | floor) // 0' "$LIMITS" 2>/dev/null)
[[ "$at" =~ ^[0-9]+$ ]] && [ "$at" -gt 0 ] && [ "$at" -lt 9999999999 ] && [ "$at" -le "$(date +%s)" ] && h5=""
# The owner's Switchboard switches (ops.usage_watch_7d / _5h): a window switched off never warns.
watching() { # 7d|5h
  local v; v=$(printenv "WEEKLY_HINT_WATCH_$(printf '%s' "$1" | tr a-z A-Z)")
  [ -n "$v" ] || v=$(bash "$HOME/.claude/scripts/pol/pol.sh" get "ops.usage_watch_$1" 2>/dev/null)
  [ "$v" != off ]
}
# No line can be set below 50, so a calm window costs no lookup.
said7=""; said5=""
[[ "$wk" =~ ^[0-9]+$ ]] && [ "$wk" -ge 50 ] && watching 7d && said7=$(POLICY_LIMITS="$LIMITS" bash "$HOME/.claude/scripts/policy.sh" general 2>/dev/null)
[[ "$h5" =~ ^[0-9]+$ ]] && [ "$h5" -ge 50 ] && watching 5h && said5=$(POLICY_LIMITS="$LIMITS" bash "$HOME/.claude/scripts/policy.sh" 5h 2>/dev/null)
rank() { case "$1" in STRONG*) echo 2;; WARN*) echo 1;; *) echo 0;; esac; }
hot7=$(rank "$said7"); hot5=$(rank "$said5")
[ "$hot7" -gt 0 ] || [ "$hot5" -gt 0 ] || exit 0

STATE="/tmp/claude-weeklyhint-${SID:0:8}"
# A /clear wipes the model's memory but not this sid-keyed cooldown, so the
# fresh context would not know the window is hot. hook_clear_reset drops the
# stale cooldown once per clear (owner ask 2026-08-21: it fires so it KNOWS).
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null && hook_clear_reset "${SID:0:8}" "$STATE"
now=$(date +%s); last=0; was7=0; was5=0
[ -f "$STATE" ] && read -r last was7 was5 < "$STATE"
[[ "$last" =~ ^[0-9]+$ ]] || last=0
[[ "$was7" =~ ^[0-9]$ ]] || was7=0
[[ "$was5" =~ ^[0-9]$ ]] || was5=0
[ $(( now - last )) -lt 2700 ] && [ "$hot7" -le "$was7" ] && [ "$hot5" -le "$was5" ] && exit 0
echo "$now $hot7 $hot5" > "$STATE"
printf '{"ts":"%s","sid":"%s","week_pct":%s,"h5_pct":%s}\n' "$(date -u +%FT%TZ)" "${SID:0:8}" "${wk:-null}" "${h5:-null}" >> "$HOME/.claude/logs/weekly-usage-hint.jsonl" 2>/dev/null || true

# An owner message that asks for the work IS the go (owner, 2026-12-03: "ESPECIALLY WHEN I
# GAVE YOU THE SPEC BUT DID NOT TELL YOU TO WAIT FOR MY REVIEW"). The cost line still gets said.
GO="If the user's latest message already asks for this work (a spec, \"build it\", \"go\"), that is the go: state the cost in one line and proceed. Otherwise"
BIG="BIG action (workflow/fleet, large ingestion, opus-or-higher seat, long generation)"
MUTE="(mute: touch ~/.claude/.no-weekly-usage-hint; switch a window off in Switchboard: ops.usage_watch_7d / ops.usage_watch_5h)"

if [ "$hot7" -gt 0 ]; then
  tier="${said7%%	*}"; detail="${said7#*	}"
  if [ "$tier" = "STRONG" ]; then
    echo "[weekly-usage · STRONG] ${detail}. $GO, before any $BIG name its cost in one line and get an explicit go; one ask per 45m window, a press-on holds until the next. Snooze only per session, owner-approved: hook-snooze.sh add weekly-usage --for 4h --scope session $MUTE"
  else
    echo "[weekly-usage] ${detail:-Weekly window at ${wk}%}. $GO, before any $BIG estimate its cost in one line, tell the user, and get an explicit go. One ask per 45m window: if the user already pressed on since this nudge, proceed without re-asking until the next one. $MUTE"
  fi
fi
if [ "$hot5" -gt 0 ]; then
  tier="${said5%%	*}"; detail="${said5#*	}"
  label="[usage · 5h]"; [ "$tier" = "STRONG" ] && label="[usage · 5h · STRONG]"
  echo "$label ${detail:-5h window at ${h5}%}. The 5h window resets within hours, so prefer waiting for it over trimming the work. $GO, before any $BIG name its cost in one line and get an explicit go. $MUTE"
fi

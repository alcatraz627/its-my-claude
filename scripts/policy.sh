#!/usr/bin/env bash
# policy.sh: one reader for every usage window, with the owner's thresholds.
#
# Prints TIER<TAB>detail and exits 0 (OK or UNKNOWN), 1 (WARN), 2 (STRONG).
# A tier is advisory: the caller still runs; the line asks it to weigh value.
# Every line is the owner's policy, set in Switchboard; the number is the default
# (owner ruling 2026-09-18, idream-tracks-0918, D5 note):
#   fable    on the general week: WARN above ops.fable_warn_pct (80), STRONG above
#            ops.fable_strong_pct (90)
#   codex    on the codex week: WARN above ops.codex_warn_pct (80). Its stand-down
#            is ops.codex_gate_pct, which is not this script's job
#   general  on the general week: WARN above ops.usage7d_warn_pct (80), STRONG above
#            ops.usage7d_danger_pct (90). Snoozable per session only.
# Sources: ~/.claude/widgets/.limits.json (statusline) and the codex cache that
# codex-usage-gate.py maintains. A missing or stale source is UNKNOWN, never OK.
#
#   5h       on the 5h window, on plans that have one: WARN above ops.usage5h_amber_pct
#            (80), STRONG above ops.usage5h_red_pct (90), the lines usage5h.py slows and parks at
#
#   astra    the fable tiers, on the codex weekly window: WARN above
#            ops.astra_warn_pct (80), STRONG above ops.astra_strong_pct (90)
#            (owner, 2026-12-12: "astra limits like fable does")
#
#   policy.sh fable|codex|astra|general|5h [--json]
# Test overrides: POLICY_LIMITS, POLICY_CODEX, POLICY_MAX_AGE_S (default 1800).
set -uo pipefail
LANE="${1:-}"; shift || true
JSON=0; [ "${1:-}" = "--json" ] && JSON=1
LIMITS="${POLICY_LIMITS:-$HOME/.claude/widgets/.limits.json}"
CODEX="${POLICY_CODEX:-$HOME/.claude/adapters/codex/state/limits.json}"
MAX_AGE="${POLICY_MAX_AGE_S:-1800}"
case "$LANE" in fable|codex|astra|general|5h) ;; *) echo "usage: policy.sh fable|codex|astra|general|5h [--json]" >&2; exit 64;; esac
command -v jq >/dev/null 2>&1 || { printf 'UNKNOWN\tjq unavailable\n'; exit 0; }

say() { # tier detail
  if [ "$JSON" = 1 ]; then jq -cn --arg l "$LANE" --arg t "$1" --arg d "$2" '{lane:$l, tier:$t, detail:$d}'
  else printf '%s\t%s\n' "$1" "$2"; fi
  case "$1" in WARN) exit 1;; STRONG) exit 2;; *) exit 0;; esac
}
fresh() { # file -> 0 if younger than MAX_AGE
  [ -f "$1" ] || return 1
  local age=$(( $(date +%s) - $(stat -f %m "$1" 2>/dev/null || stat -c %Y "$1" 2>/dev/null || echo 0) ))
  [ "$age" -le "$MAX_AGE" ]
}
line() { # policy key, default -> the owner's percentage
  local v; v=$(bash "${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}" get "$1" 2>/dev/null)
  [[ "$v" =~ ^[0-9]+$ ]] || v="$2"
  printf '%s' "$v"
}
reset_in() { # epoch -> "resets in 2d 4h"
  local s=$(( ${1:-0} - $(date +%s) )); [ "$s" -le 0 ] && { echo "reset due"; return; }
  printf 'resets in %dd %dh' $(( s / 86400 )) $(( (s % 86400) / 3600 ))
}

case "$LANE" in
  fable|general)
    fresh "$LIMITS" || say UNKNOWN "no fresh general limits at $LIMITS (statusline not rendering?)"
    wk=$(jq -r '(.week.pct | tonumber? | floor) // empty' "$LIMITS" 2>/dev/null)
    [[ "$wk" =~ ^[0-9]+$ ]] || say UNKNOWN "no numeric week pct in $LIMITS"
    rs=$(reset_in "$(jq -r '.resets_at_weekly // 0' "$LIMITS" 2>/dev/null)")
    if [ "$LANE" = fable ]; then
      fw=$(line ops.fable_warn_pct 80); fs=$(line ops.fable_strong_pct 90)
      if [ "$wk" -gt "$fs" ]; then say STRONG "general week at ${wk}% ($rs): prefer not to seat fable; if you think it is worth it, ask the owner in one line"
      elif [ "$wk" -gt "$fw" ]; then say WARN "general week at ${wk}% ($rs): say in the Model Plan what fable buys here that opus does not"
      else say OK "general week at ${wk}%"; fi
    else
      gw=$(line ops.usage7d_warn_pct 80); gd=$(line ops.usage7d_danger_pct 90)
      if [ "$wk" -gt "$gd" ]; then say STRONG "general week at ${wk}% ($rs): before any big action name its cost and get a go; snoozable per session only"
      elif [ "$wk" -gt "$gw" ]; then say WARN "general week at ${wk}% ($rs): estimate big actions in one line before running them"
      else say OK "general week at ${wk}%"; fi
    fi;;
  5h)
    # Only on plans that have a 5h window (Max x5); Max x10 sends none, which is UNKNOWN.
    fresh "$LIMITS" || say UNKNOWN "no fresh general limits at $LIMITS (statusline not rendering?)"
    h5=$(jq -r '(.["5h"].pct | tonumber? | floor) // empty' "$LIMITS" 2>/dev/null)
    [[ "$h5" =~ ^[0-9]+$ ]] || say UNKNOWN "no 5h window on this plan"
    at=$(jq -r '(.resets_at | tonumber? | floor) // 0' "$LIMITS" 2>/dev/null)
    # A reading whose own reset is past describes a window that is over (usage-gate.sh does the same).
    [[ "$at" =~ ^[0-9]+$ ]] && [ "$at" -gt 0 ] && [ "$at" -lt 9999999999 ] && [ "$at" -le "$(date +%s)" ] \
      && say UNKNOWN "5h reading predates its reset"
    rs=$(reset_in "$at")
    hw=$(line ops.usage5h_amber_pct 80); hd=$(line ops.usage5h_red_pct 90)
    if [ "$h5" -gt "$hd" ]; then say STRONG "5h window at ${h5}% ($rs): before any big action name its cost and get a go"
    elif [ "$h5" -gt "$hw" ]; then say WARN "5h window at ${h5}% ($rs): estimate big actions in one line before running them"
    else say OK "5h window at ${h5}%"; fi;;
  codex|astra)
    fresh "$CODEX" || say UNKNOWN "no fresh codex limits at $CODEX (run codex-usage-gate.py --fresh)"
    # Codex sends its week as "secondary" beside a 5-hour window, and as "primary" when it is alone.
    week='[.rateLimits.secondary, .rateLimits.primary] | map(select(. != null and (.windowDurationMins // 10080) >= 10080)) | first'
    used=$(jq -r "$week | .usedPercent // empty" "$CODEX" 2>/dev/null)
    [[ "$used" =~ ^[0-9]+$ ]] || say UNKNOWN "no weekly usedPercent in $CODEX"
    rs=$(reset_in "$(jq -r "$week | .resetsAt // 0" "$CODEX" 2>/dev/null)")
    if [ "$LANE" = astra ]; then
      aw=$(line ops.astra_warn_pct 80); as=$(line ops.astra_strong_pct 90)
      if [ "$used" -gt "$as" ]; then say STRONG "codex week at ${used}% ($rs): prefer sol; if astra is worth it here, ask the owner in one line"
      elif [ "$used" -gt "$aw" ]; then say WARN "codex week at ${used}% ($rs): say what astra buys here that sol does not"
      else say OK "codex week at ${used}%"; fi
    fi
    if [ "$used" -gt "$(line ops.codex_warn_pct 80)" ]; then say WARN "codex week at ${used}% ($rs): weigh whether this review is worth the quota; a spent quota is fine if it helped"
    else say OK "codex week at ${used}%"; fi;;
esac

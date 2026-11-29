#!/usr/bin/env bash
# 38-intake.sh: when the owner asks for a document or for something to be made
# "better", point the agent at /intake before it drafts.
#
# Why: in the 2026-11 behaviour audit, every document written for a team or PM
# reader took three or more versions, and asks named by a quality ("improve",
# "hard to skim") were built to the agent's own idea of done. /intake had zero
# loads in 30 sessions. Owner ruling D11a runs this as an experiment over the
# next five such asks; D7a allowed it only once its heed is measured, which the
# skill-invoked check armed below does.
#
# Fires at most once per session and at most MAX_FIRES times in all, then goes
# quiet for good: the experiment is five asks, not a standing nudge. Each fire
# arms a heed check that reads heeded when the agent calls the intake skill.
# The count lives in ~/.claude/.turn-state/intake-hint-fires; delete it to rerun.
#
# Mute: touch ~/.claude/.no-intake-hint

set -uo pipefail
[ -f "$HOME/.claude/.no-intake-hint" ] && exit 0

PROMPT=$(cat)
[ -z "$PROMPT" ] && exit 0
case "$PROMPT" in /*) exit 0 ;; esac   # a slash command already names its instrument

MAX_FIRES="${INTAKE_HINT_MAX:-5}"
COUNT_FILE="$HOME/.claude/.turn-state/intake-hint-fires"
n=0; [ -f "$COUNT_FILE" ] && n=$(tr -dc '0-9' < "$COUNT_FILE"); n=${n:-0}
[ "$n" -ge "$MAX_FIRES" ] && exit 0

HIT=$(INTAKE_PROMPT="$PROMPT" python3 - <<'PY' 2>/dev/null
import os, re
t = os.environ.get("INTAKE_PROMPT", "").lower()
# A document someone else will read: asked for by its kind.
doc = re.search(
    r"\b(write|draft|prepare|put together|create|make)\b[^.?!\n]{0,40}"
    r"\b(doc|docs|document|readme|report|memo|brief|guide|runbook|proposal|"
    r"pr description|write-?up|changelog|release notes|spec|one-?pager|summary for)\b", t)
# A quality-named ask: the definition of done is the reader's, not stated.
quality = re.search(
    # "improve" and "confusing" only as an ask about a thing: a bare "improve"
    # fired on questions ("what have we done to improve X") in a real-prompt run.
    r"\b(improve (it|this|that|these|the|how)|polish|clean (it|this) up|"
    r"make (it|this) (better|clearer|readable)|hard to (skim|read|follow)|"
    r"feels? (off|dated|wrong)|reads? (badly|poorly)|"
    r"(is|are|feels?|looks?|reads?) (so |too |really )?confusing)\b", t)
if doc or quality:
    print("hit")
PY
)
[ "$HIT" = hit ] || exit 0

SID="${CLAUDE_HINT_SID:-${CLAUDE_CODE_SESSION_ID:-}}"
[ -n "$SID" ] || exit 0
. "$HOME/.claude/scripts/hooks/inject-once.sh" 2>/dev/null || true
if command -v inject_once_session >/dev/null 2>&1; then
  inject_once_session "$SID" intake-hint fired || exit 0
fi

mkdir -p "$(dirname "$COUNT_FILE")" 2>/dev/null || true
printf '%s' "$((n + 1))" > "$COUNT_FILE" 2>/dev/null || true
bash "$HOME/.claude/scripts/hooks/heed-writeback.sh" arm intake skill-invoked intake "$SID" >/dev/null 2>&1 || true

cat <<'HINT'
[intake-hint] This reads as a document ask or a "make it better" ask. Before drafting,
run /intake: name the reader, the scope ceiling, and what "done" or "better" means to
them. Skip it if the ask already states all three. Mute: touch ~/.claude/.no-intake-hint
HINT

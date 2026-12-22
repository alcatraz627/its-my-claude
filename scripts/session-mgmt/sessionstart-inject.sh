#!/usr/bin/env bash
# sessionstart-inject.sh: the synchronous SessionStart injection lane.
#
# Context-injecting hooks must be SYNCHRONOUS (their whole purpose is stdout that
# Claude Code reads into the session) and must speak SessionStart's schema. The
# individual injectors below were registered inside the async hook-orchestrator,
# whose run.sh sends every task's stdout to /dev/null AND which is itself marked
# async: so their injections were silently dropped (dream insights, pending
# proposals, the post-crash /catchup hint, health/settings warnings all went
# nowhere). On top of that they emit the legacy top-level {"additionalContext"}
# shape, not SessionStart's {"hookSpecificOutput":{...}}.
#
# This one synchronous hook fixes both at once: it runs each injector with the
# real SessionStart payload, extracts its additionalContext value (accepting
# either schema), merges them, and emits ONE correctly-shaped SessionStart object.
# Side-effect-only SessionStart tasks stay in the async orchestrator where they
# belong.
#
# Runtime contract: a DIRECT (non-async) SessionStart hook in settings.json.
# Reads the payload on stdin, prints one {hookSpecificOutput} object when any
# injector produced context, nothing otherwise. Always exits 0.
# Mute the whole lane: touch ~/.claude/.no-sessionstart-inject

set -uo pipefail
[ -f "$HOME/.claude/.no-sessionstart-inject" ] && exit 0
command -v jq >/dev/null 2>&1 || exit 0

INPUT=$(cat 2>/dev/null || echo '{}')

# The session id rides to injectors as INJECT_SID: dream-insights stamps its
# ledger records with it, so the first-prompt lane can dedupe against what
# THIS session was shown: not whatever session happened to inject last
# (item-15 gate finding 1, 2026-07-14).
INJECT_SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
export INJECT_SID

# The injectors, in display order. Each is a script that reads the SessionStart
# payload on stdin and prints {additionalContext|hookSpecificOutput} or nothing.
INJECTORS=(
  "$HOME/.claude/scripts/session-mgmt/post-compact-reality-check.sh"
  # Side-effect-only exception to the "side-effects belong in async" note above:
  # the sentinel it writes must exist BEFORE the first PostToolUse, and only this
  # synchronous lane guarantees that ordering. See the script's own header.
  "$HOME/.claude/scripts/session-mgmt/post-clear-counter-reset.sh"
  # After /clear in the same window, loads the checkpoint the cleared session
  # just dumped; in a new tab, offers one recent checkpoint in one line.
  "$HOME/.claude/scripts/session-mgmt/resume-inject.sh"
  "$HOME/.claude/scripts/dream/dream-insights.sh"
  # pending-proposals.sh retired (migration 0031). Dream-learned rules used to be
  # injected here from their own untriaged store, every session, with no path to a
  # decision. They now file onto the one backlog and surface via backlog-surface.sh
  # (last in this list) with every other proposal.
  "$HOME/.claude/scripts/dream/dream-metrics-context.sh"
  # i-dream outcome rows that fail right now, once per change (review-maint-1019 D3).
  "$HOME/.claude/scripts/dream/idream-verify-inject.sh"
  "$HOME/.claude/scripts/session-mgmt/detect-stale-session.sh"
  "$HOME/.claude/scripts/health-check.sh"
  # Which mechanical gates are muted right now (gcc-map v4 gate 1a, 2026-09-05).
  "$HOME/.claude/scripts/session-mgmt/muted-gates.sh"
  "$HOME/.claude/scripts/validate-settings-hooks.sh"
  "$HOME/.claude/scripts/hooks/backlog-surface.sh"
  # Names the standards layers that apply to the repo this session starts in (2026-12-06).
  "$HOME/.claude/scripts/standards/standards-inject.sh"
  # What the owner's policy allows and blocks, and that allowed means no approval ask.
  "$HOME/.claude/scripts/pol/policy-inject.sh"
  # What the owner would like more or less of when agents pick models and hand work over.
  "$HOME/.claude/scripts/pol/leans-inject.sh"
  # The owner's messages to every agent, and leftovers of this project past their date.
  "$HOME/.claude/scripts/pol/notices-inject.sh"
  # Inside a versable-git clone only: its staging and release branches and GCP project.
  "$HOME/.claude/scripts/versable/envs-inject.sh"
)

# Per-injector cap so one slow/hung script can't freeze session start. Use
# timeout/gtimeout if available; otherwise run bare (these are all sub-second).
runner() {
  if command -v timeout >/dev/null 2>&1; then timeout 8 bash "$1"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout 8 bash "$1"
  else bash "$1"; fi
}

TMP=$(mktemp -d 2>/dev/null) || exit 0
pids=()
i=0
for inj in "${INJECTORS[@]}"; do
  [ -f "$inj" ] || { i=$((i + 1)); continue; }
  ( printf '%s' "$INPUT" | runner "$inj" > "$TMP/$i.out" 2>/dev/null ) &
  pids+=($!)
  i=$((i + 1))
done
# ${pids[@]+…}: macOS bash 3.2 treats an empty array as unset under set -u
# (latent here: only if every injector file were missing).
for p in ${pids[@]+"${pids[@]}"}; do wait "$p" 2>/dev/null; done

# Merge each injector's additionalContext (accept either schema), in order.
merged=""
fired=0
j=0
while [ "$j" -lt "$i" ]; do
  f="$TMP/$j.out"
  j=$((j + 1))
  [ -s "$f" ] || continue
  ctx=$(jq -r '(.additionalContext // .hookSpecificOutput.additionalContext // empty)' "$f" 2>/dev/null)
  [ -z "$ctx" ] && continue
  if [ -z "$merged" ]; then merged="$ctx"; else merged="$merged"$'\n\n---\n\n'"$ctx"; fi
  fired=$((fired + 1))
done

rm -rf "$TMP" 2>/dev/null || true
[ -z "$merged" ] && exit 0

# Record start-time injection cost to the plug-events ledger (FIRED side).
sid=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
bash "$HOME/.claude/scripts/ledger/plug-log.sh" --plug sessionstart-lane --lifecycle start --outcome injected --chars "${#merged}" --session "$sid" --tags "injectors:$fired" >/dev/null 2>&1 || true

jq -nc --arg c "$merged" \
  '{hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $c}}'
exit 0

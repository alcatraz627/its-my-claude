#!/usr/bin/env bash
# hint-injector.sh: UserPromptSubmit hook that runs all hinters and aggregates
# their output into a single additionalContext injection.
#
# Hinters live in ~/.claude/hinters/ and are executed in sort order (00-, 10-, etc).
# Each hinter reads the prompt from stdin and emits at most one hint line to stdout.
# Hinters that emit nothing are silently skipped.
#
# Each hinter is hard-capped at 2s (see _cap_hinter below) so a runaway can't
# stall the prompt. Hinters should still aim for <100ms; the cap is a backstop.
#
# Output: JSON {"hookSpecificOutput": {"additionalContext": "..."}} to stdout.

# Keyword advice is for what a person typed: see hook_should_run. Reads stdin once and
# hands the same bytes on to the code below.
HOOK_STDIN=$(cat)
if . "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null; then
  hook_should_run owner-turn || exit 0
  hook_is_automated_prompt "$(printf '%s' "$HOOK_STDIN" | jq -r '.prompt // empty' 2>/dev/null)" && exit 0
fi
exec 0< <(printf '%s' "$HOOK_STDIN")

set -uo pipefail

HINTER_DIR="${HOME}/.claude/hinters"

[[ -d "$HINTER_DIR" ]] || exit 0

# Read hook input from stdin
INPUT=$(cat 2>/dev/null || echo "{}")

# Extract prompt text from hook input
PROMPT=$(echo "$INPUT" | jq -r '.prompt // ""' 2>/dev/null || echo "")
[[ -z "$PROMPT" ]] && exit 0

# The payload carries session_id (same field ctx-signal-nudge.sh:22 and
# persona-suggest.sh:23 read); only .prompt was being passed on. A hinter that
# keeps per-session state had no way to know whose turn it was, so 35-correction-
# loop.sh keys on the DATE when the env var is unset, pooling every session
# running that day into one window. Exported, not piped, so no hinter's stdin
# contract changes and one that ignores it is unaffected.
CLAUDE_HINT_SID=$(echo "$INPUT" | jq -r '.session_id // ""' 2>/dev/null || echo "")
export CLAUDE_HINT_SID

# Hard per-hinter time cap so one slow hinter can't stall the user's prompt.
# macOS ships no `timeout`; fall back to a perl alarm (a pending alarm survives
# exec, so it still kills the bash that replaces perl).
TIMEOUT_BIN=$(command -v timeout 2>/dev/null || command -v gtimeout 2>/dev/null || true)
_cap_hinter() {
    if [[ -n "$TIMEOUT_BIN" ]]; then
        "$TIMEOUT_BIN" 2 bash "$1" 2>/dev/null
    else
        # No `timeout` on macOS. Fork the hinter into its OWN process group and
        # kill the whole group on alarm: a plain alarm+exec only kills the
        # shell, leaving a hung child holding the output pipe open past the cap
        # (verified: it didn't time out at all). This kills children too.
        perl -e 'my $p=fork; if($p==0){setpgrp(0,0); exec(@ARGV) or exit 127} local $SIG{ALRM}=sub{kill "KILL",-$p}; alarm 2; waitpid($p,0)' bash "$1" 2>/dev/null
    fi
}

# They share nothing, so all of them run at once and the prompt waits for the slowest, not the sum.
SAID=$(mktemp -d "${TMPDIR:-/tmp}/hinters.XXXXXX") || exit 0
trap 'rm -rf "$SAID"' EXIT
for hinter in "$HINTER_DIR"/*.sh; do
    [[ -f "$hinter" ]] || continue
    [[ -x "$hinter" ]] || continue
    # A hinter's test suite sits beside it as NN-slug.test.sh and matches the
    # glob above. Skip it by name, not by mode: an executable test file would
    # otherwise run on every prompt of every session (it happened, 2026-08-20
    # to 2026-09-05). Guard: scripts/hint-injector.test.sh
    [[ "$hinter" == *.test.sh ]] && continue

    echo "$PROMPT" | _cap_hinter "$hinter" > "$SAID/$(basename "$hinter")" &
done
wait

# Read back in the order of their names, which is the order the hints are shown in.
HINTS=""
for hinter in "$SAID"/*.sh; do
    [[ -s "$hinter" ]] || continue
    hint=$(<"$hinter")
    if [[ -n "$hint" ]]; then
        # One fire row per hinter that spoke, so a hint's reach is countable and
        # can be paired with its heed rows. Named without the sort prefix
        # (30-affirm-nudge.sh -> affirm-nudge) to match the id a heed check uses.
        _slug=$(basename "$hinter" .sh); _slug="${_slug#[0-9][0-9]-}"
        CLAUDE_SESSION_ID="$CLAUDE_HINT_SID" bash "$HOME/.claude/scripts/hooks/warn-log.sh" \
            --hook "$_slug" --action nudge >/dev/null 2>&1 || true
        if [[ -n "$HINTS" ]]; then
            HINTS="${HINTS}\n${hint}"
        else
            HINTS="$hint"
        fi
    fi
done

[[ -z "$HINTS" ]] && exit 0

# Emit aggregated hints as additionalContext.
# Note (2026-05-15): hookSpecificOutput MUST include hookEventName per Claude
# Code's UserPromptSubmit hook contract. Prior version omitted this, which
# caused payloads to land as `hook_non_blocking_error` (still visible to the
# model via stdout, but marked as malformed). Fix surfaced via atone tone
# investigation; see assets/reports/20260515-backend-session-tone-investigation/.
CONTEXT=$(printf '%b' "$HINTS")
jq -cn --arg ctx "$CONTEXT" '{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": $ctx
  }
}'

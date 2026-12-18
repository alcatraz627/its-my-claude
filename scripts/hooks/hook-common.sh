#!/usr/bin/env bash
# hook-common.sh: small primitives shared across the Stop / PreToolUse hooks.
#
# What this is, in human terms: two operations that a dozen hooks each hand-rolled
# a copy of: deriving a short per-session tag for /tmp marker paths, and the
# "fire once per distinct claim, then step aside on repeats" loop-safety check.
# Centralizing them fixes one latent bug (an absent session id produced a dangling
# marker path like /tmp/claude-<name>-) and gives new hooks one correct copy to
# source instead of pasting the idiom yet again. Provenance: the 2026-07-11 hook
# subsystem audit, assets/reports/20260711-subsystem-review/hooks.md §2c, §3.
#
# Source it (defines functions only: sourcing has no side effects):
#   . "$HOME/.claude/scripts/hooks/hook-common.sh"

# hook_is_automated_prompt <prompt>: did a machine write this prompt, not a person?
#
# The one list lives in automated-prompts.txt, shared with hookpop.py and every reader.
hook_is_automated_prompt() {
  local prompt="${1:-}" prefix
  prompt="${prompt#"${prompt%%[![:space:]]*}"}"
  while IFS= read -r prefix; do
    [ -n "$prefix" ] || continue
    case "$prompt" in "$prefix"*) return 0 ;; esac
  done < "$HOME/.claude/scripts/hooks/automated-prompts.txt"
  return 1
}

# hook_should_run <population>: should a hook written for this population act now?
#
# Advice is for someone reading the reply. In a headless claude -p run or a keep-warm
# ping nobody is, so advice there only buys another paid turn. Safety guards must never
# call this: they hold whoever is running. The Python twin is hookpop.should_run.
#   owner-turn  only when a person may read the reply: not headless, not a keep-warm ping
#   no-wake     everywhere but a keep-warm ping, for a gate a headless run also has to meet
hook_should_run() {
  local population="${1:-owner-turn}" sid="${CLAUDE_CODE_SESSION_ID:-}"
  if [ "${HOOK_TEST:-}" = 1 ] && [ "${HOOK_POPULATION_TEST:-}" != 1 ]; then return 0; fi
  if [ -n "$sid" ] && [ -e "${KEEPWARM_WAKE_DIR:-/tmp}/claude-keepwarm-wake-${sid:0:8}" ]; then return 1; fi
  [ "$population" = no-wake ] && return 0
  case "${CLAUDE_CODE_ENTRYPOINT:-}" in sdk*) return 1 ;; esac
  return 0
}

# hook_background_live <stop-input-json>: is background work still running for this session?
#
# A reply that is waiting on a running job has not stopped working, so a gate should not
# push it on. Claude Code lists these in background_tasks. The inbox watcher runs for the
# whole session, so it does not count. The Python twin is hookpop.background_live.
hook_background_live() {
  printf '%s' "${1:-}" | jq -e '[.background_tasks[]? | select(.status == "running")
    | select(((.command // "") | contains("watch-inbox")) | not)] | length > 0' >/dev/null 2>&1
}

# hook_sid8 <session_id>: echo an 8-char, marker-safe session tag.
#
# Returns the first 8 characters of the session id, or the literal "nosid" when
# the id is empty. Every hook builds /tmp marker paths as
# /tmp/claude-<name>-<sid8>; without this guard an absent session_id collapses the
# path to a dangling "/tmp/claude-<name>-" suffix, so unrelated turns collide on
# one marker. Only 1 of ~29 hand-rolled call sites guarded this (audit §2c).
hook_sid8() {
  local sid="${1:-}"
  local s8="${sid:0:8}"
  if [ -n "$s8" ]; then printf '%s' "$s8"; else printf 'nosid'; fi
}

# hook_loop_check <marker_path> <content>: loop-safety signature check.
#
# Decides whether <content> is a NEW trigger this session or a REPEAT of the one
# already recorded at <marker_path>, using the shasum-signature idiom every Stop
# hook copies by hand. Records the new signature as a side effect so the next call
# sees it. The caller keeps its own divergent behaviour (block vs soft vs silent,
# heed-logging) around this decision: this owns only the mechanism.
#
#   returns 0  → NEW: the signature differs from the stored one (or none was
#                stored / could be computed). The marker has been updated to this
#                signature; the caller should fire (block / soft).
#   returns 1  → REPEAT: an identical, non-empty signature is already stored. The
#                caller should step aside (soft note / silent), NOT re-fire.
#
# An unhashable/empty signature (e.g. shasum unavailable) is treated as NEW, which
# matches the `[ "$sig" = "$prev" ] && [ -n "$sig" ]` guard every call site used.
hook_loop_check() {
  local marker="${1:-}" content="${2:-}"
  local sig prev
  sig=$(printf '%s' "$content" | shasum 2>/dev/null | awk '{print $1}')
  prev=""
  [ -f "$marker" ] && prev=$(cat "$marker" 2>/dev/null)
  if [ -n "$sig" ] && [ "$sig" = "$prev" ]; then
    return 1
  fi
  printf '%s' "$sig" > "$marker" 2>/dev/null || true
  return 0
}

# hook_box <title> [width]: wrap stdin in a titled box, echo it to stdout.
#
# Gives a blocking reason a shape the reader can scan instead of a wall of text.
# The body arrives on stdin so a caller can build it with printf and pipe it in;
# long lines are wrapped on word boundaries so nothing runs off the edge.
#
#   reason=$(printf 'line one\nline two\n' | hook_box "⛔ MY GATE")
#
# The box is deliberately open on the right: a top rule, a left rail, a bottom
# rule, and no closing column. That is the shape rules/surface-hook-nudges-to-user.md
# tells the agent to re-render hook output in, so a reason built here can be
# pasted into a reply verbatim. It also sidesteps the alignment bug the closed
# form invites: box-drawing characters and emoji occupy more display columns
# than bash counts, so a right border drifts by a column or two per line and the
# raggedness is exactly what the box was added to avoid.
hook_box() {
  local title="${1:-}" width="${2:-72}" line
  local rule='' i=0
  # Fill to `width` after the title, or a short tail if the title already runs long.
  local fill=$(( width - ${#title} - 4 ))
  [ "$fill" -lt 3 ] && fill=3
  while [ "$i" -lt "$fill" ]; do rule="${rule}─"; i=$((i + 1)); done
  printf '┌─ %s %s\n' "$title" "$rule"
  # -s breaks on spaces so words stay whole; the 2 accounts for the "│ " rail.
  # fold leaves the break space at the end of the line, so trim before printing.
  # The `|| [ -n "$line" ]` is load-bearing: read reports failure on a final line
  # with no newline, and callers build these bodies with printf, which routinely
  # ends without one. Without it the last line of every reason is dropped.
  fold -s -w $((width - 2)) 2>/dev/null | sed 's/[[:space:]]*$//' \
  | while IFS= read -r line || [ -n "$line" ]; do
      if [ -n "$line" ]; then printf '│ %s\n' "$line"; else printf '│\n'; fi
    done
  # width - 1 dashes, because the corner character is itself the first column.
  # Counting a full `width` here made every box one character wider at the
  # bottom than at the top, in every box this ever drew.
  rule=''; i=0
  while [ "$i" -lt $((width - 1)) ]; do rule="${rule}─"; i=$((i + 1)); done
  printf '└%s\n' "$rule"
}

# hook_box_kind <kind> <name> [attr] [width]: vocab-aware hook_box.
#
# Composes the v2 anatomy (emoji emitter, kind · name title, heavy rails for
# gates, right-anchored attr) by delegating to scripts/box/box.sh, so a
# hook-composed box and an agent-composed box read one dialect from one
# vocabulary (scripts/box/vocab.tsv). Body arrives on stdin exactly like
# hook_box, and is captured BEFORE the delegate runs so a failed delegate
# cannot eat it. Falls back to a plain hook_box title when box.sh is missing
# or fails: a hook degrades, never dies, on a half-installed tree.
hook_box_kind() {
  local kind="${1:-}" name="${2:-}" attr="${3:-}" width="${4:-72}" body out
  local boxsh="${BOX_SH:-$HOME/.claude/scripts/box/box.sh}"
  body=$(cat)
  if [ -x "$boxsh" ]; then
    if [ -n "$attr" ]; then
      out=$(printf '%s\n' "$body" | "$boxsh" "$kind" "$name" --attr "$attr" --width "$width" 2>/dev/null) || out=''
    else
      out=$(printf '%s\n' "$body" | "$boxsh" "$kind" "$name" --width "$width" 2>/dev/null) || out=''
    fi
    if [ -n "$out" ]; then printf '%s\n' "$out"; return 0; fi
  fi
  printf '%s\n' "$body" | hook_box "$kind · $name" "$width"
}

# hook_owner_wrap <surface> <hook> [model-text]: mark stdin as text for the OWNER.
#
# A session with the gcc-mods plugin draws the block on <surface> (toast, log,
# band, pane:nudges, pane:tasks, ask) and removes it from what the model reads,
# handing the model <model-text> instead when one is given. A session without
# the plugin (Codex, claude -p, the plugin switched off) sees the tag as plain
# text and behaves exactly as before, so keep the "surface this verbatim"
# instruction INSIDE the block. Attribute values must not contain a double quote.
hook_owner_wrap() {
  local surface="${1:-toast}" hook="${2:-hook}" model="${3:-}" body
  body=$(cat)
  if [ -n "$model" ]; then
    printf '<owner surface="%s" hook="%s" model="%s">\n%s\n</owner>\n' "$surface" "$hook" "$model" "$body"
  else
    printf '<owner surface="%s" hook="%s">\n%s\n</owner>\n' "$surface" "$hook" "$body"
  fi
}

# hook_clear_reset <sid8> <counter_file>: reset a per-process counter after /clear.
#
# The per-process counters keyed by ${PPID} (the tool tally, ctx %) survive a
# /clear because /clear does not restart the Claude process: so their pre-clear
# values leak into the fresh session (false auto-checkpoint / ctx-pressure /
# todo-discipline nudges). The SessionStart source==clear injector cannot reach
# those PPID files (its own PPID is the orchestrator's), so it drops a session-
# keyed sentinel `/tmp/claude-clear-reset-<sid8>`; the reader: which DOES know
# the right PPID: calls this at the top to drop a stale counter. Idempotent:
# once the reader rewrites its counter, the counter's mtime beats the sentinel,
# so it will not reset again this session.
hook_clear_reset() {
  local sid8="${1:-}" counter="${2:-}"
  [ -n "$sid8" ] && [ -n "$counter" ] || return 0
  local sentinel="/tmp/claude-clear-reset-${sid8}"
  if [ -f "$sentinel" ] && [ -f "$counter" ] && [ "$sentinel" -nt "$counter" ]; then
    rm -f "$counter" 2>/dev/null || true
  fi
}

# hook_cmd_skeleton: blank the CONTENTS of quoted regions in a shell command,
# so a matcher sees what the command INVOKES rather than what it merely MENTIONS.
#
# The mention-versus-invocation bug is this account's standing hook defect class:
# 17 hooks match against `.tool_input.command` raw, so any command carrying a
# quoted string that happens to contain `gh`, `rm`, a protected path, or a banned
# flag reads as an invocation of it. Three false fires landed in one session on
# 2026-08-15 alone (cli-gating on a python string, protect-atone-raw twice on a
# path quoted inside a JSON payload).
#
# USE IT AS THE SECOND STAGE, never the first. Match the raw command as before,
# and only when that hits, re-check against the skeleton:
#
#     printf '%s' "$cmd" | rg -q "$PAT" || exit 0          # cheap, unchanged
#     printf '%s' "$cmd" | hook_cmd_skeleton | rg -q "$PAT" || exit 0   # confirm
#
# That ordering keeps the cost at zero for the vast majority of commands, which
# never match at all, and pays roughly 2ms only on a candidate. Do not invert it.
#
# Quote characters are preserved and their contents become spaces, so the command
# skeleton keeps its token boundaries. Blanking to spaces rather than to a filler
# character matters: it separates tokens instead of welding them into new ones.
#
# Scope, stated because a helper that hides its limits is worse than none: this
# handles single quotes, double quotes, and backslash escapes. It does NOT parse
# heredoc bodies, command substitution, or ANSI-C `$'...'` quoting. A heredoc body
# is still raw text to a matcher, so a hook that must be right about heredocs
# needs its own handling.
#
# QUOTE STATE DOES NOT CARRY ACROSS NEWLINES. awk resets per record, so in a
# multi-line quoted argument only the FIRST line is blanked and lines 2..N are
# treated as bare text. A `git commit -m "subject\n\nbody"` therefore keeps its
# body visible to a matcher. This is why a guard whose whole job is to read the
# CONTENTS of a quoted argument must not be migrated: see the note below on
# guard-commit-signature, where a single-line trailer would be blanked away and
# the guard silently disarmed while the multi-line form still matched. That
# split behaviour is worse than either outcome alone, because the guard would
# pass its own tests on whichever form the test happened to use.
#
# DO NOT MIGRATE A SECURITY GUARD TO THIS. The filter assumes quoted text is
# inert prose, and for a guard protecting against a dangerous ACTION that
# assumption is false: `eval "export ANTHROPIC_API_KEY=x"` and `bash -c "<destructive>"`
# both put a real invocation inside quotes, so blanking would DISARM the guard
# rather than de-noise it. The trade differs by guard:
#
#   nuisance guard  (prefer-rg, prefer-read, a path-mention notice)
#       a false fire costs an interrupted turn, a miss costs nothing.
#       Migrate. The filter only ever removes noise.
#
#   security guard  (credentials, destructive deletes, push gates, tmp-jail)
#       a false fire costs an interrupted turn, a MISS can be unrecoverable.
#       Do NOT migrate. Accept the false fires, or teach the guard to see
#       through `eval` and `bash -c` explicitly before touching its matcher.
#
# There is a THIRD category the cost-of-miss split alone does not catch, found
# 2026-08-16 while migrating the nuisance tier: a guard whose matcher targets the
# CONTENTS of a quoted argument rather than the command being run. Blanking is
# not de-noising there, it is deleting the only thing the guard reads.
# guard-commit-signature is the live example: every banned trailer arrives inside
# `commit -m "..."`, so the skeleton erases exactly what it exists to catch. Ask
# not only "what does a miss cost" but "does this guard read the quotes?": if it
# does, it stays raw no matter how cheap its misses are.
#
# This is the cost-of-miss question from features/hook-design.md applied to the
# matcher rather than to the consequence, and it is the reason this helper is
# opt-in per hook instead of being wired into a shared reader.
hook_cmd_skeleton() {
  awk '
  {
    line = $0; out = ""; state = 0   # 0 bare, 1 single-quoted, 2 double-quoted
    n = length(line)
    for (i = 1; i <= n; i++) {
      c = substr(line, i, 1)
      if (state == 0) {
        if (c == "\\" && i < n) { out = out c substr(line, i+1, 1); i++ }
        else if (c == "'"'"'") { out = out c; state = 1 }
        else if (c == "\"")    { out = out c; state = 2 }
        else out = out c
      } else if (state == 1) {
        if (c == "'"'"'") { out = out c; state = 0 } else out = out " "
      } else {
        if (c == "\\" && i < n) { out = out "  "; i++ }
        else if (c == "\"") { out = out c; state = 0 }
        else out = out " "
      }
    }
    print out
  }'
}

# hook_snoozed <hook-id>: is this hook snoozed here and now? (owner D3a, 2026-09-18)
#
# Reads ~/.claude/hooks/snooze.jsonl through hook-snooze.sh check, matching the
# global scope, this project (cwd prefix) and this session. Returns 0 when a live
# row matches and prints one line naming who snoozed it, until when, and why,
# once per session, so a snoozed hook never goes silent. Only the tune-able
# dozen call this; a mechanical guard stays dumb (owner, 2026-09-18).
hook_snoozed() {
  local id="${1:-}" sid8="${2:-${CLAUDE_CODE_SESSION_ID:-nosid}}"; sid8="${sid8:0:8}"
  local row
  row=$(bash "$HOME/.claude/scripts/hooks/hook-snooze.sh" check "$id" --session "$sid8" 2>/dev/null) || return 1
  local mark="/tmp/claude-snoozed-$id-$sid8"
  if [ ! -f "$mark" ]; then
    touch "$mark" 2>/dev/null
    jq -cn --arg m "[snoozed] $row" '{systemMessage: $m}' 2>/dev/null
  fi
  return 0
}

# hook_last_assistant_text <stop-input-json> [transcript_path]: the reply this Stop is about.
#
# The text of the message that just ended the turn, for a Stop hook to inspect.
# Claude Code hands every Stop hook that message as `last_assistant_message`, so
# read it from there. The transcript is only a fallback (an older harness, a test
# fed a bare transcript), because the transcript on disk lags: when a Stop hook
# runs, the newest assistant record is often not flushed yet, so a hook that tails
# the file sees the PREVIOUS message. Measured over 3 days of real transcripts
# (2026-10-12..15): 10 of 11 filename-dot blocks quoted the message before the
# one just sent, and 54 of 65 offending messages were never checked at all.
#
# Prints the text (possibly empty) and returns 0 when it found a message, 1 when it
# found none. Callers keep their own `[ -n "$text" ] || exit 0`.
hook_last_assistant_text() {
  local input="${1:-}" tp="${2:-}" lam last
  lam=$(printf '%s' "$input" | jq -r '.last_assistant_message // empty' 2>/dev/null)
  if [ -n "$lam" ]; then printf '%s\n' "$lam"; return 0; fi
  [ -n "$tp" ] && [ -f "$tp" ] || return 1
  last=$(tail -n 400 "$tp" 2>/dev/null | jq -rc 'select(.type=="assistant") | select(any(.message.content[]?; .type=="text"))' 2>/dev/null | tail -n 1)
  [ -n "$last" ] || return 1
  printf '%s' "$last" | jq -r '.message.content[]? | select(.type=="text") | .text' 2>/dev/null
}

# hook_heed_note <hook-id> <session_id> <key> fired|clean: heed tracking for a hook
# that fires on a tool call and is answered by the NEXT call on the same thing.
#
# A hook that blocks or nudges a Write, an Edit or a Bash call cannot see whether
# the advice was taken unless it remembers what it said. This remembers, per
# (hook, session, key), and the next time the hook runs on the same key it settles
# the earlier fire into a kind:heed row:
#   fired  this run fires on <key>. An earlier unsettled fire on the same key was
#          NOT heeded (the same thing came back), so record heeded:false for it;
#          then remember this fire.
#   clean  this run looked at <key> and did not fire. An earlier fire on the same
#          key WAS heeded (the call changed), so record heeded:true and forget it.
# <key> names what the advice was about: a file path for an edit hook, "grep" for a
# session-wide Bash nudge. A key that is never looked at again stays unsettled,
# which is an honest gap, never a fabricated miss. Markers live in /tmp, are keyed
# by session so one session never settles another's fires, and need no cleanup.
# Never fails and never prints: a hook must not break on its own telemetry.
hook_heed_note() {
  local hook="${1:-}" sid8="${2:-}" key="${3:-}" what="${4:-}" m h
  [ -n "$hook" ] && [ -n "$key" ] && [ -n "$what" ] || return 0
  sid8=$(hook_sid8 "$sid8")
  # The common case on a busy hook is "clean with nothing pending": answer it with
  # a shell glob, before paying for a hash.
  if [ "$what" = clean ] && ! compgen -G "/tmp/claude-heedkey-${hook}-${sid8}-*" >/dev/null; then return 0; fi
  h=$(printf '%s' "$key" | shasum 2>/dev/null | cut -c1-10)
  [ -n "$h" ] || return 0
  m="/tmp/claude-heedkey-${hook}-${sid8}-${h}"
  case "$what" in
    fired)
      if [ -f "$m" ]; then
        bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook "$hook" --heed-of "${hook}:${sid8}" --heeded false >/dev/null 2>&1 || true
      fi
      : > "$m" 2>/dev/null || true
      ;;
    clean)
      if [ -f "$m" ]; then
        bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook "$hook" --heed-of "${hook}:${sid8}" --heeded true >/dev/null 2>&1 || true
        rm -f "$m" 2>/dev/null || true
      fi
      ;;
  esac
  return 0
}

# ── Soft rails (conventions/soft-rails.md): shell side ───────────────────────
#
# A soft rail blocks by default and lets the agent through once, for one target,
# when it mints a skip with a written reason. These helpers are the shared half of
# the bash rails (guard-structural-claim.sh, guard-policy.sh); the Python rails
# carry the same shape inline (guard-living-doc.py is the reference).
#
#   softrail_mint <rail> <hook-name> <target> <reason>   the agent's way past: exit 0 minted, 2 refused
#   softrail_take <rail> <target> <session-id>           consume a live skip; prints its reason, returns 0
#   softrail_log  <rail> <action> <target> <session-id> [reason]
#   softrail_snoozed <rail>                              the owner's expiring off-switch (hook-snooze.sh)
#
# State and log paths are overridable for tests: SOFT_RAIL_STATE, SOFT_RAIL_LOG.
SOFTRAIL_TTL=600
SOFTRAIL_MIN_WORDS=6
SOFTRAIL_MIN_CHARS=30

softrail_state() { printf '%s' "${SOFT_RAIL_STATE:-$HOME/.claude/state/soft-rail-skips}"; }

softrail_token() { # <rail> <target>: the file a skip for this target lives in
  local h; h=$(printf '%s' "$2" | shasum -a 256 2>/dev/null | cut -c1-20)
  printf '%s/%s-%s.json' "$(softrail_state)" "$1" "$h"
}

# The log keeps what a call was, never the credentials in it: a held curl or deploy carries its token in its arguments.
SOFTRAIL_REDACT_PL='s/(authorization["\x27]?\s*[:=]\s*)(?:(?:bearer|basic|token|digest)\s+)?[^\s"\x27,}]+/${1}[redacted]/gi;
s/\b(bearer|basic)\s+[A-Za-z0-9._~+\/=-]{6,}/$1 [redacted]/gi;
s/(\s(?:-u|--user|--proxy-user|--oauth2-bearer)[\s=]+)(?:"[^"]*"|\x27[^\x27]*\x27|\S+)/${1}[redacted]/gi;
s/(["\x27]?[\w.-]*(?:token|secret|passw(?:or)?d|api[_-]?key|access[_-]?key|private[_-]?key|credential)[\w.-]*["\x27]?\s*[:=]\s*["\x27]?)[^\s"\x27&,}]+/${1}[redacted]/gi;
s/(\b[a-z][a-z0-9+.-]*:\/\/[^\/\s:@]+:)[^@\s\/]+@/${1}[redacted]@/gi;
s/\b(?:sk-|ghp_|gho_|ghs_|github_pat_|xox[abprs]-|AKIA|AIza|glpat-)[A-Za-z0-9_-]{8,}/[redacted]/g;'

softrail_redact() { # <text>: the text with credentials masked
  printf '%s' "$1" | perl -pe "$SOFTRAIL_REDACT_PL" 2>/dev/null || printf '[unredactable]'
}

softrail_log() { # <rail> <action> <target> <session-id> [reason]
  local log="${SOFT_RAIL_LOG:-$HOME/.claude/logs/soft-rails.jsonl}" target reason
  mkdir -p "$(dirname "$log")" 2>/dev/null || return 0
  target=$(softrail_redact "$3"); reason=$(softrail_redact "${5:-}")
  jq -cn --arg ts "$(date +%Y-%m-%dT%H:%M:%S)" --arg rail "$1" --arg action "$2" --arg target "$target" \
    --arg session "$4" --arg reason "$reason" \
    '{ts:$ts, rail:$rail, action:$action, target:$target, session:$session} + (if $reason == "" then {} else {reason:$reason} end)' \
    >> "$log" 2>/dev/null || true
}

softrail_mint() { # <rail> <hook-name> <target> <reason>
  local rail="$1" hook="$2" target="$3" reason="$4" words sid
  reason=$(printf '%s' "$reason" | sed -E 's/^[[:space:]]+|[[:space:]]+$//g')
  words=$(printf '%s' "$reason" | wc -w | tr -d ' ')
  if [ "$words" -lt "$SOFTRAIL_MIN_WORDS" ] || [ "${#reason}" -lt "$SOFTRAIL_MIN_CHARS" ]; then
    printf '%s skip refused: the reason must say why this case is the exception, in at least %s words. It is logged and read in the weekly hook review.\n' "$hook" "$SOFTRAIL_MIN_WORDS"
    return 2
  fi
  sid="${CLAUDE_CODE_SESSION_ID:-}"
  mkdir -p "$(softrail_state)" 2>/dev/null || return 2
  jq -cn --arg t "$target" --arg r "$reason" --arg s "$sid" --argjson ts "$(date +%s)" \
    '{target:$t, reason:$r, ts:$ts, session:$s}' > "$(softrail_token "$rail" "$target")" || return 2
  softrail_log "$rail" skip-minted "$target" "$sid" "$reason"
  printf '%s skip minted: the next attempt at this target passes once, within ten minutes. Reason logged.\n' "$hook"
}

softrail_take() { # <rail> <target> <session-id>: prints the reason, returns 0 when a live skip was consumed
  local f claim tok ts tsess; f=$(softrail_token "$1" "$2")
  [ -f "$f" ] || return 1
  tok=$(cat "$f" 2>/dev/null)
  ts=$(printf '%s' "$tok" | jq -r '.ts // 0' 2>/dev/null)
  case "$ts" in ''|*[!0-9.]*) rm -f "$f"; return 1;; esac   # an unreadable token is no use to anyone
  [ $(( $(date +%s) - ${ts%%.*} )) -le "$SOFTRAIL_TTL" ] || { rm -f "$f"; return 1; }
  # A skip minted by another session is theirs: leave it for them rather than spend it on a call they have not made.
  tsess=$(printf '%s' "$tok" | jq -r '.session // ""' 2>/dev/null)
  if [ -n "$tsess" ] && [ -n "${3:-}" ] && [ "$tsess" != "$3" ]; then return 1; fi
  # Renaming first means two racing calls cannot both spend the same skip.
  claim="$f.used-$$"
  mv "$f" "$claim" 2>/dev/null || return 1
  rm -f "$claim"
  printf '%s' "$tok" | jq -r '.reason // ""' 2>/dev/null
}

softrail_snoozed() { # <rail>
  bash "${SOFT_RAIL_SNOOZE:-$HOME/.claude/scripts/hooks/hook-snooze.sh}" check "$1" >/dev/null 2>&1
}

#!/usr/bin/env bash
# guard-git-push.sh: HARD push gate for main/master + protected repos (PreToolUse:Bash).
#
# Pushing to a shared branch is a fresh-approval action every single time: "one
# approval is not blanket." The problem this closes: a context compaction silently
# strips the "not yet approved to push" state while preserving task momentum, so a
# resumed session pushes to main believing it was cleared. Advisory rules don't
# survive that; a gate does. Sibling of guard-user-commit.sh (which gates commit
# creation: push was deliberately left untouched there; this fills that gap).
#
# WHAT IS GATED (any one):
#   - the push targets main / master (explicit refspec token, --all/--mirror, or the
#     current checkout is main/master), OR
#   - the repo is protected (same surface as guard-user-commit: a git-common-dir in
#     ~/.claude/protected-repos.list, or a tracked .claude/require-user-commit marker).
# Feature-branch pushes in unprotected repos pass freely: no friction on normal work.
#
# APPROVAL has three user-owned channels, all single-use per push:
#   1. Typed line: the block prints a nonce; the owner types "approve push
#      <nonce>" as an ordinary message from any client, and push-approve-prompt.sh
#      (UserPromptSubmit) writes the sentinel. Only a human types a prompt, so the
#      agent cannot actuate it, and nothing waits: the agent keeps working and
#      raises the push with the owner in its own words until he answers. This is
#      the channel; the two below are fallbacks.
#   2. Ask-tool answer: push-approve-ask.sh (PostToolUse on AskUserQuestion)
#      writes the sentinel on a pick of "Approve push <nonce>". It halts the turn
#      until the owner answers and the harness skipped it on three of five picks
#      (2026-09-08), so the block text no longer recommends it.
#   3. Sentinel fallback (the owner's own terminal shell): ~/.claude/.push-approved-<session_id>
# The block message prints the exact command. It MUST be run by the user with the
# `! ` prefix (which runs in the user's own shell and bypasses PreToolUse hooks):
# NOT by the agent. The gate consumes (deletes) the sentinel on the allowed push,
# so every gated push needs a fresh approval. That single-use property is also what
# makes it survive compaction correctly: a stale approval can authorise at most one
# push, never a blanket session. It is also for THAT push: approval-hold.py ties each
# nonce to the repo, remote, refs and flags it was printed for, so an approval for one
# push never lets another through, and several can wait at once. (A native osascript dialog was the first channel;
# it failed open and is disabled below.)
#
# DELIBERATE DEVIATION (mirrors guard-user-commit): NO self-liftable mute file. A
# `touch ~/.claude/.no-*-gate` a would let the very agent this gate exists to stop
# lift it. To disable, the USER removes the repo from the protected list / stops
# pushing to main. This hook ALSO blocks the agent from creating the sentinel itself
# (anti-self-lift): only the user's out-of-band `! touch` can.
set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
input=$(cat 2>/dev/null) || exit 0

cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
[ -n "$cmd" ] || exit 0

# session_id sanitised to a safe filename fragment (UUIDs are alnum+dash already).
sid_safe=$(printf '%s' "$sid" | tr -c 'A-Za-z0-9._-' '_')
[ -n "$sid_safe" ] || sid_safe="nosession"
SENTINEL="$HOME/.claude/.push-approved-${sid_safe}"

blockjson() { jq -cn --arg r "$1" '{decision:"block", reason:$r}' 2>/dev/null || true; exit 0; }

# No anti-self-lift string-scan. An earlier version blocked any command that
# merely NAMED the sentinel path alongside "touch"/">"/"tee": which false-fired
# on existence checks and on any command that just DISPLAYS the approval
# instructions (they contain "touch <sentinel>"). Raw-string scanning of the
# command can't tell a write from a mention (see command-scanning-guards-state),
# and by the hook-design cost-of-false-fire test that guard was a bad bet: high
# FP cost, low marginal benefit. The real protection is the push gate below plus
# the block message telling the agent not to self-approve: the same trust model
# guard-user-commit.sh uses for its protection config.

# ── Reduce the command to the pushes it would actually run ──────────────────
# shell-scan.py reads the string like a shell: `bash -c "git push origin main"`,
# `/usr/bin/git push origin +main` and `command git push` come out as a plain
# `git push ...` line, while `echo "git push origin main"` and a commit message
# naming a push come out as nothing. If the scanner is missing or fails, the raw
# command is judged as before.
SHELL_SCAN="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)/shell-scan.py"
if cmd_norm=$(printf '%s' "$cmd" | python3 "$SHELL_SCAN" push 2>/dev/null); then
  cmd="$cmd_norm"
fi
[ -n "$cmd" ] || exit 0

# ── Is this a git push at all? ───────────────────────────────────────────────
GIT_PUSH_RE='(^|[;&|[:space:](])git([[:space:]]+-C[[:space:]]+[^[:space:]]+|[[:space:]]+-c[[:space:]]+[^[:space:]]+|[[:space:]]+--[[:alnum:]-]+(=[^[:space:]]*)?)*[[:space:]]+push([[:space:]]|$|")'
printf '%s' "$cmd" | grep -qE "$GIT_PUSH_RE" || exit 0

# ── Resolve the repo the push runs in (git -C > last `cd` > cwd) ──────────────
expand_tilde() { case "$1" in "~"|"~/"*) printf '%s%s' "$HOME" "${1#\~}";; *) printf '%s' "$1";; esac; }
target="$cwd"; seg_cd=""; push_seg=""
while IFS= read -r seg; do
  if printf '%s' "$seg" | grep -qE "$GIT_PUSH_RE"; then
    push_seg="$seg"
    c_opt=$(printf '%s' "$seg" | sed -nE 's/.*git[[:space:]]+-C[[:space:]]+([^[:space:]]+).*/\1/p' | head -1)
    if [ -n "$c_opt" ]; then target=$(expand_tilde "$c_opt")
    elif [ -n "$seg_cd" ]; then target="$seg_cd"; fi
    break
  fi
  cd_opt=$(printf '%s' "$seg" | sed -nE 's/^[[:space:]]*cd[[:space:]]+([^[:space:]]+).*/\1/p' | head -1)
  [ -n "$cd_opt" ] && seg_cd=$(expand_tilde "$cd_opt")
done <<EOF
$(printf '%s' "$cmd" | tr ';\n' '\n\n' | sed -E 's/&&|\|\|/\n/g')
EOF
[ -n "$target" ] || target="$cwd"

common_dir_of() {
  local p="$1" cdir
  cdir=$(git -C "$p" rev-parse --git-common-dir 2>/dev/null) || return 0
  [ -n "$cdir" ] || return 0
  case "$cdir" in
    /*) (cd "$cdir" 2>/dev/null && pwd -P) ;;
    *)  (cd "$p" 2>/dev/null && cd "$cdir" 2>/dev/null && pwd -P) ;;
  esac
}
tgt_common=$(common_dir_of "$target")
[ -n "$tgt_common" ] || exit 0   # not a git repo → nothing to gate

# ── Decide whether this push is gated ────────────────────────────────────────
gated=0; why=""

# (1) protected repo: same detection as guard-user-commit
if [ -f "$HOME/.claude/protected-repos.list" ]; then
  while IFS= read -r entry; do
    entry="${entry%%#*}"; entry=$(printf '%s' "$entry" | sed -E 's/^[[:space:]]+|[[:space:]]+$//g')
    [ -n "$entry" ] || continue
    e_common=$(common_dir_of "$(expand_tilde "$entry")")
    if [ -n "$e_common" ] && [ "$e_common" = "$tgt_common" ]; then
      gated=1; why="protected repo (~/.claude/protected-repos.list: $entry)"; break
    fi
  done < "$HOME/.claude/protected-repos.list"
fi
if [ "$gated" = 0 ]; then
  top=$(git -C "$target" rev-parse --show-toplevel 2>/dev/null)
  [ -n "$top" ] && [ -f "$top/.claude/require-user-commit" ] && { gated=1; why="protected repo (marker $top/.claude/require-user-commit)"; }
fi

# (2) targets main/master. The gate reads the REFSPEC, not the checkout: HEAD is
# only consulted when the push names no ref at all (a bare `git push`), because a
# bare push goes to the current branch's upstream. Judging by HEAD alone blocked
# `push origin --delete canary` from main and killed compound calls whose push
# targeted a feature branch (automation-d8ff1149, 2026-08-20: eight spent canary
# branches stranded on the remote).
if [ "$gated" = 0 ]; then
  # Non-flag tokens after `push`: first is the remote, the rest are refspecs.
  push_args=$(printf '%s' "$push_seg" | sed -E 's/.*[[:space:]]push([[:space:]]|$)/\1/' | tr ' ' '\n' | grep -vE '^-|^$' || true)
  n_args=$(printf '%s' "$push_args" | grep -c . || true)
  if printf '%s' "$push_seg" | grep -qE '(^|[[:space:]:=/+])(main|master)([[:space:]]|$)'; then
    gated=1; why="push targets main/master (explicit ref)"
  elif printf '%s' "$push_seg" | grep -qE '[[:space:]]--(all|mirror)([[:space:]]|$)'; then
    gated=1; why="push --all/--mirror can update main/master"
  elif [ "${n_args:-0}" -ge 2 ]; then
    : # explicit ref named and it is not main/master → a feature push or a branch
      # delete (--delete/-d/:ref all leave the ref as a non-flag token); HEAD is irrelevant
  else
    br=$(git -C "$target" rev-parse --abbrev-ref HEAD 2>/dev/null)
    case "$br" in main|master) gated=1; why="bare push while checked out on $br (no refspec; the push goes to $br's upstream)";; esac
  fi
fi

# ── The owner's policy (pol.sh), for everything the protected list does not own ──
# A protected repo keeps its per-push approval whatever the policy says: the old
# store stays authoritative until the owner retires it. Otherwise git.push_main
# decides main/master (allow skips the approval, block refuses, ask is the flow
# below) and git.push decides every other branch.
. "${BASH_SOURCE[0]%/*}/../pol/when-on.sh" 2>/dev/null || when_on() { return 1; }
pol_get() {
  if when_on; then
    local answer
    answer=$(bash "${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}" get "$1" --cwd "$target" --decision 2>/dev/null) || return
    IFS=$'\t' read -r pol_value pol_reason <<<"$answer"
  else
    pol_value=$(bash "${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}" get "$1" --cwd "$target" 2>/dev/null)
  fi
}
pol_reason=""
pol_value=""
pol_off() {
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook push-gate --action block-policy --heeded unknown --detail "$1" >/dev/null 2>&1 || true
  blockjson "⛔ The owner has switched off $2 for this repo (policy $1 = block).${pol_reason:+ $pol_reason.} Do not ask the owner to approve it: tell them the push is off, and that they can turn it on in the menu bar policy panel. The commits stay local; carry on with the rest of the work."
}
case "$why" in
  "protected repo"*) ;;
  "") pol_get git.push
      [ "$pol_value" = "block" ] && pol_off git.push "pushing branches"
      exit 0 ;;   # feature-branch push in an unprotected repo → allow
  *) pol_get git.push_main
     case "$pol_value" in
       allow) bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook push-gate --action allow-policy --heeded yes >/dev/null 2>&1 || true
              exit 0 ;;
       block) pol_off git.push_main "pushing to main" ;;
     esac ;;
esac

# ── Which push this is ───────────────────────────────────────────────────────
# Repo, remote, refs and the flags that change what happens. A bare push and the
# same push spelled out are one push, so a retry in other words still matches.
push_id() {
  local br line args flags remote refs
  br=$(git -C "$target" rev-parse --abbrev-ref HEAD 2>/dev/null)
  printf '%s' "$tgt_common"
  while IFS= read -r line; do
    printf '%s' "$line" | grep -qE "$GIT_PUSH_RE" || continue
    line=$(printf '%s' "$line" | sed -E 's/.*[[:space:]]push([[:space:]]|$)/\1/' | tr -s '[:space:]' '\n' | grep -v '^$')
    flags=$(printf '%s\n' "$line" | grep '^-' | grep -vxE -e '-u|--set-upstream|-q|--quiet|-v|--verbose|--progress|--no-progress|--porcelain' | sort -u | tr '\n' ' ')
    args=$(printf '%s\n' "$line" | grep -v '^-')
    remote=$(printf '%s\n' "$args" | sed -n 1p)
    refs=$(printf '%s\n' "$args" | sed 1d | sed -E 's#^refs/heads/##; s#^([^:+]+):\1$#\1#' | sort -u | tr '\n' ' ')
    [ -n "$remote" ] || remote=$(git -C "$target" config "branch.$br.remote" 2>/dev/null || echo origin)
    [ -n "$refs" ] || refs="$br "
    printf '|%s|%s|%s' "$remote" "$refs" "$flags"
  done <<EOF
$(printf '%s' "$cmd" | tr ';' '\n' | sed -E 's/&&|\|\|/\n/g')
EOF
}
PUSH_ID=$(push_id)
HOLDS="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)/approval-hold.py"

# ── Gated: consume a valid approval, or block with a nonce the owner can pick ──
NONCE_FILE="$HOME/.claude/.push-nonce-${sid_safe}"
if [ -f "$SENTINEL" ] && python3 "$HOLDS" use "$NONCE_FILE" "$SENTINEL" "$PUSH_ID" 2>/dev/null; then
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook push-gate --action allow-approved --heeded yes >/dev/null 2>&1 || true
  exit 0
fi

# The typed-line channel. The block below prints a nonce; the owner types
# "approve push <nonce>" as an ordinary message from any client, and
# push-approve-prompt.sh (UserPromptSubmit) writes the sentinel, because only a
# human types a prompt. The nonce file is the pending push, or several, each with
# its own nonce. A push keeps its nonce for as long as it waits and it never
# expires on the owner (he comes back late from mobile; a rotated nonce would cost
# him a second round, owner 2026-09-08). It is cleared by the allowed push above,
# or by his "cancel push".
push_line=$(printf '%s' "$push_seg" | tr -s '[:space:]' ' ' | cut -c1-300)
nonce=$(python3 "$HOLDS" ask "$NONCE_FILE" "$PUSH_ID" \
  "$(jq -cn --arg t "$target" --arg w "$why" --arg c "$push_line" '{target:$t, why:$w, call:$c}')" "$SENTINEL" 2>/dev/null)
[ -n "$nonce" ] || nonce=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')

# ── DISABLED: the native-dialog approval channel is NOT SAFE here ────────────
#
# Shipped 2026-07-11 (prop-20260706-070113-7d), REMOVED as an approval channel
# 2026-07-13 after it was caught failing OPEN on a live push to main.
#
# In this environment `osascript -e 'display dialog …'` returns in ~1 second with
#   button returned:Approve this push, gave up:false
# WITHOUT the dialog ever being drawn for a human. Something in the automation
# layer answers it. The gate read that as "the user approved" and let the push
# through: twice, on real pushes to main, silently.
#
# Why the tests missed it: every branch was exercised against a STUBBED osascript
# on PATH. The stub behaved as documented; the real binary does not. A security
# gate must be exercised against the real dependency, never a stub: the stub can
# only confirm the logic you already believe.
#
# The invariant this violated: an approval channel must be one the AGENT CANNOT
# ACTUATE. A dialog the agent's own process can cause to return "approved" is not
# an approval: it is a rubber stamp the agent holds. The sentinel below is safe
# precisely because the user must create it out-of-band with `! touch`, in their
# own shell, where PreToolUse hooks do not run.
#
# Do not re-enable a GUI channel without first proving, on the target machine,
# that an UNCLICKED dialog burns its full `giving up after N` timeout and returns
# `gave up:true`. If it returns instantly, it is being auto-answered and cannot
# carry authority. (`PUSHGATE_DIALOG_NOTIFY=1` may be added later for a
# notify-only dialog that grants nothing: but it must never gate the exit.)

bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook push-gate --action block --heeded unknown >/dev/null 2>&1 || true
# A refused call runs nothing, so a commit chained before the push never landed
# either; agents kept assuming it had (prop-20260821-120243-1a). The nonce file is
# the registration of the pending push, so say whether it really exists
# (prop-20261006-081004-a1).
if [ -s "$NONCE_FILE" ] && [ "$(jq -r '.nonce // empty' "$NONCE_FILE" 2>/dev/null)" = "$nonce" ]; then
  registration="The pending push is registered in the nonce file $NONCE_FILE (it holds the nonce below); the owner's \"approve push $nonce\" is matched against that file. The push itself has not run."
else
  registration="The nonce file $NONCE_FILE could not be written, so the pending push is NOT registered and \"approve push $nonce\" will not be matched. Tell the owner the push is stuck, and use the terminal fallback below."
fi
refused="This refused the WHOLE Bash call, not just the push: nothing in it ran. If it chained a commit or other work before the push, that did not happen either; run that on its own first, then ask for the push.
$registration
"
blockjson "⛔ PUSH GATE: this push needs fresh user approval ($why).
$refused
Pushing to a shared branch is a per-push approval: one approval is never blanket,
and a context compaction may have wiped an earlier one. Do NOT work around this
(no --no-verify, no editing the protection config, no creating the sentinel yourself).

Instead:
  1. Show the user what will be pushed:  git -C \"$target\" log --oneline @{u}.. 2>/dev/null || git -C \"$target\" log --oneline -3
  2. Print the user this line ONCE, bare on its own line, then keep working on
     other things. They type it back as an ordinary message from any client
     (terminal, web, mobile) and a hook writes the sentinel:
          approve push ${nonce}
     Do NOT call AskUserQuestion for this: it halts the turn until they answer,
     and the harness skipped its hook on three of five picks (2026-09-08). The
     nonce never expires. Until they answer, hold them to it in your own words
     whenever you report to them: say the push is the thing you cannot finish
     without them, and repeat the line. Do not retry the push before a
     [push-gate] line says it is approved. If they say pushes here are fine in
     general, tell them git.push_main can be set to allow for this repo in the
     menu bar policy panel, so no line is needed next time. They can also type:
     cancel push
     Fallback in their own terminal shell only (dead from web and mobile):
          ! echo ${nonce} >> ${SENTINEL}
  3. When a [push-gate] line says the sentinel is written, re-run the same push.
     The approval is single-use and for this push only: another repo, branch or
     flag needs its own.

If you believe this repo/branch should not be gated, ASK THE USER: that call is theirs."

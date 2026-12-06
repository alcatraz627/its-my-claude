#!/usr/bin/env bash
# guard-owner-keys.sh: any agent change to ~/.frontdesk/owner-keys waits for the owner.
#
# That folder holds the public keys frontdesk, claude-ipc and the csync agent
# trust as the owner. An agent that rewrote strict.pem could sign its own policy
# changes and pass as the owner, so every write there goes to the owner as a
# permission prompt in the TUI (owner ruling 2026-12-06: "changes to it have to
# be approved by me in the tui"). Reads pass.
#
# PreToolUse on Bash|Edit|Write|MultiEdit|NotebookEdit. There is no mute file on
# purpose: a mute is a file the agent could create itself.
#
# Limits: a Bash command that reaches the folder through a variable or a script
# file it does not name is not seen. Services that write there outside Claude
# Code (frontdesk itself) are not touched by this hook.

set -uo pipefail

input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0

KEYS="${FRONTDESK_OWNER_KEYS_DIR:-$HOME/.frontdesk/owner-keys}"
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)

# Every ask is logged with what it asked on, so the owner can review why a prompt
# appeared: hooks/warn-events.jsonl rows with hook_id guard-owner-keys.
# ask <message> <what it asked on: the file or the command> <short reason for the log>
ask() {
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-owner-keys --action ask --heeded unknown \
    --cwd "$cwd" --target "$(printf '%s' "${2:-}" | head -c 400)" --detail "${3:-$1}" >/dev/null 2>&1 || true
  jq -cn --arg r "Owner keys guard: $1 The keys in $KEYS are trusted as you by frontdesk, claude-ipc and the csync agent. Approve only if you asked for this change." \
    '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"ask",permissionDecisionReason:$r}}'
  exit 0
}

# Resolve a path the way the filesystem will, so ~, .., and symlinked parents all count.
resolve() {
  python3 -c 'import os,sys; print(os.path.realpath(os.path.expanduser(sys.argv[1])))' "$1" 2>/dev/null
}

keys_real=$(resolve "$KEYS")
[ -n "$keys_real" ] || exit 0

inside() {
  case "$1" in "$keys_real"|"$keys_real"/*) return 0;; esac
  return 1
}

case "$tool" in
  Edit|Write|MultiEdit|NotebookEdit)
    fp=$(printf '%s' "$input" | jq -r '.tool_input.file_path // .tool_input.notebook_path // empty' 2>/dev/null)
    [ -n "$fp" ] || exit 0
    case "$fp" in /*|~*) ;; *) [ -n "$cwd" ] && fp="$cwd/$fp";; esac
    real=$(resolve "$fp")
    inside "$real" && ask "$tool on $fp." "$fp" "$tool"
    exit 0
    ;;
  Bash)
    cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
    [ -n "$cmd" ] || exit 0
    cwd_real=""
    [ -n "$cwd" ] && cwd_real=$(resolve "$cwd")
    names=0
    # The folder's path, not the word: guard-owner-keys.sh and its tests share the word.
    case "$cmd" in *"$keys_real"*|*"$KEYS"*|*".frontdesk/owner-keys"*) names=1;; esac
    if [ "$names" = 0 ] && ! { [ -n "$cwd_real" ] && inside "$cwd_real"; }; then
      exit 0
    fi
    # Read the command the way the shell would: a commit message or an ipc
    # message that names the folder is text, not a write, and passes.
    reason=$(printf '%s' "$cmd" | python3 "$HOME/.claude/scripts/hooks/owner-keys-bash.py" "$keys_real" "$cwd_real" "$KEYS" 2>/dev/null)
    rc=$?
    if [ "$rc" = 0 ]; then
      [ -n "$reason" ] && ask "this command would change the owner keys folder ($reason)." "$cmd" "$reason"
      exit 0
    fi
    # The parser could not read it: fall back to the strict check below.
    # A plain read passes: a read-only first word, no redirect into a file, no in-place flag.
    first=$(printf '%s' "$cmd" | awk '{print $1}')
    case "$first" in
      ls|cat|head|tail|stat|file|rg|grep|wc|shasum|sha256sum|md5|bat|less|test|"[")
        if ! printf '%s' "$cmd" | rg -q '(^|[^0-9&])>|\btee\b|(^|[[:space:]])-i([[:space:]]|$)|[;&|`]|\$\('; then
          exit 0
        fi ;;
    esac
    ask "this command touches the owner keys folder: $cmd" "$cmd" "unparsed command names the folder"
    ;;
  *) exit 0 ;;
esac

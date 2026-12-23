#!/usr/bin/env bash
# guard-policy-store.sh: agents read the owner's policy; they never change it.
#
# The policy store is how the owner tells agents what they may do, so an agent
# that could edit it could grant itself anything. This hook refuses agent
# writes to policy.json, leans.json and notices.json in ~/.claude/policy (and their backups, lock
# and temp files) through Write, Edit or Bash, and refuses the mutating pol.sh
# verbs. leans.py and notices.py refuse their own mutating verbs from an agent shell. pol.sh
# refuses those verbs from an agent shell too; this is the second layer, and
# the one that also covers a hand-rolled jq > policy.json.
#
# registry.json is deliberately NOT guarded: it declares which policies exist,
# the way code does, and changes to it go through commit review like code.
#
# The owner is never blocked: the menu bar panel and the owner's own terminal
# do not run through Claude Code hooks.
#
# Known limit, accepted: this reads the command line, so a script written
# elsewhere and then run can still edit the file from inside. The agent and the
# owner are the same Unix user, so no hook can close that; the same trust model
# guard-git-push.sh states for its approval sentinel. What this stops is the
# ordinary slip: a redirect, a Write, a jq > policy.json, a File Tools write.
#
# Runtime contract: PreToolUse on Write|Edit|MultiEdit|NotebookEdit|Bash and the
# File Tools MCP write verbs.
# Exit 2 with the reason on stderr to block; exit 0 otherwise. No mute file, on
# purpose: a mute the agent could create is the bypass this hook exists to close.
set -uo pipefail
command -v jq >/dev/null 2>&1 || exit 0
input=$(cat 2>/dev/null) || exit 0
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
POLDIR="$HOME/.claude/policy"

STORE_NAME='(\.?(policy|leans|notices|when|when\.answers)\.json|\.when\.lock|\.lock|pace\.(last|previous|active)|\.pace-transform|\.(previous|last)\.tmp)'
STORE_RE='(\.claude/policy/'"$STORE_NAME"'|(\$HOME|~|'"$HOME"')/\.claude/policy/?([[:space:]"'"'"']|$))'
# A command run from inside ~/.claude can name the store relatively
# (policy/policy.json), and one run from the policy dir needs no directory at all.
case "$cwd" in
  "$POLDIR"|"$POLDIR"/*) STORE_RE="$STORE_RE"'|(^|[^[:alnum:]_.-])\.?/?'"$STORE_NAME"'([^[:alnum:]_-]|$)|(^|[[:space:]])\.{1,2}/?([[:space:]]|$)';;
  "$HOME/.claude"|"$HOME/.claude"/*) STORE_RE="$STORE_RE"'|(^|[^[:alnum:]_])(\./)?policy/'"$STORE_NAME"'|(^|[[:space:]])(\./)?policy/([[:space:]]|$)';;
esac

block() {
  printf '⛔ The policy store is owner-set only. Agents may read it (pol.sh get|json|list) but never change it. If a policy is in your way, tell the owner which key and why; they flip it in the menu bar policy panel. If the owner asked you to set it, write a plan and ask once: features/agent-policy.md, policy_plan.py.\n' >&2
  exit 2
}

# Is this path the store (or its lock, temp file, backups)? Relative paths
# resolve against the call's cwd, "~" against HOME.
is_store_path() {
  local p="$1"
  [ -n "$p" ] || return 1
  case "$p" in "~"/*) p="$HOME/${p#\~/}";; /*) ;; *) p="${cwd:-$PWD}/$p";; esac
  # Collapse ./ and ../ without touching the filesystem.
  p=$(python3 -c 'import os,sys; print(os.path.normpath(sys.argv[1]))' "$p" 2>/dev/null || printf '%s' "$p")
  [[ "$p" =~ /\.claude/policy(/$STORE_NAME.*)?$ ]]
  return $?
}

case "$tool" in
  Write|Edit|MultiEdit|NotebookEdit)
    fp=$(printf '%s' "$input" | jq -r '.tool_input.file_path // .tool_input.notebook_path // empty' 2>/dev/null)
    is_store_path "$fp" && block
    exit 0;;
  mcp__file-tools__write_structured|mcp__file-tools__write_tabular|mcp__file-tools__convert|mcp__file-tools__http_download)
    # Every File Tools verb that writes a file names its target as path or dest.
    fp=$(printf '%s' "$input" | jq -r '.tool_input.path // .tool_input.dest // empty' 2>/dev/null)
    is_store_path "$fp" && block
    exit 0;;
  Bash)
    cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
    [ -n "$cmd" ] || exit 0
    # Fast exit for the common case: nothing here names pol.sh or the store.
    [[ "$cmd" =~ (pol\.sh|policy|leans\.json|notices\.json|when\.py|when(\.answers)?\.json|\.lock|pace|\.(previous|last)\.tmp) ]] || exit 0
    if [[ "$cmd" =~ when\.py\"?[[:space:]]+((--json|--revision([=[:space:]])[0-9]+)[[:space:]]+)*(add|change|reorder|on|off|snooze|wake|remove|migrate|rollback|refresh)([[:space:]]|$) ]]; then
      block
    fi
    # Mutating pol.sh verbs, however pol.sh is spelled.
    if printf '%s' "$cmd" | grep -qE 'pol\.sh"?[[:space:]]+(set|set-for|snooze|unsnooze|clear|pace-apply)([[:space:]]|$)'; then
      # A sandboxed store (tests) is fine: POL_ROOT pointing anywhere but the real one.
      if printf '%s' "$cmd" | grep -qE 'POL_ROOT=' && ! printf '%s' "$cmd" | grep -qE 'POL_ROOT=("|'"'"')?('"$HOME"'|~|\$HOME)/\.claude/policy'; then
        exit 0
      fi
      block
    fi
    # Any write-shaped command that names the store file or the policy dir.
    if printf '%s' "$cmd" | grep -qE "$STORE_RE"; then
      if printf '%s' "$cmd" | grep -qE '(>|\btee\b|\bmv\b|\bcp\b|\brm\b|\btrash\b|\btouch\b|\bln\b|\bchmod\b|\btruncate\b|\bdd\b|\brsync\b|\binstall\b|sed[[:space:]]+-i|perl[[:space:]]+-[a-z]*i|\bpython[0-9.]*\b|\bnode\b|\bsponge\b|\bmkdir\b|\brmdir\b)'; then
        block
      fi
    fi
    exit 0;;
esac
exit 0

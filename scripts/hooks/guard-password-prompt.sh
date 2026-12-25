#!/usr/bin/env bash
# Stops an agent from putting macOS's password dialog on the owner's screen.
#
# `sfltool` lists and resets Login Items, and macOS asks for an administrator each
# time it runs. The owner kept meeting that dialog with nothing to say where it came
# from (2026-12-25). What it answers can be read without a password.
#
# PreToolUse on Bash. A mention inside quotes, a search or a commit message passes.
# Mute: touch ~/.claude/.no-password-prompt-gate
set -uo pipefail
[ -f "$HOME/.claude/.no-password-prompt-gate" ] && exit 0
input=$(cat 2>/dev/null) || exit 0
cmd=$(printf '%s' "$input" | jq -r 'select(.tool_name == "Bash") | .tool_input.command // empty' 2>/dev/null)
[ -n "$cmd" ] || exit 0
lines=$(printf '%s' "$cmd" | python3 "$HOME/.claude/scripts/hooks/shellparse.py" lines 2>/dev/null) || lines="$cmd"
printf '%s\n' "$lines" | grep -qE '^[[:space:]]*((sudo|command|exec|env|nice|time)[[:space:]]+)*([^[:space:]]*/)?sfltool([[:space:]]|$)' || exit 0
jq -cn '{hookSpecificOutput:{hookEventName:"PreToolUse", permissionDecision:"deny", permissionDecisionReason:"[password-prompt] sfltool puts a password dialog on the owner'"'"'s screen. Is a job loaded: launchctl print gui/$UID/LABEL. Did the watchdog start at login: zrecover doctor. An app'"'"'s own Launch at login: its Settings. For anything else, give the owner the command to run. Mute: touch ~/.claude/.no-password-prompt-gate"}}'
exit 0

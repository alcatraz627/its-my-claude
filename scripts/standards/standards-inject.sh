#!/usr/bin/env bash
# Tells a starting session which of the owner's standards its repo falls under.
#
# The owner kept having to say "this needs a README banner", "this app needs the Mac
# standard" per project (2026-12-06). This names the layers that apply to the repo the
# session starts in, and the docs that hold them, so the agent applies them unasked.
#
# Runs as one injector inside session-mgmt/sessionstart-inject.sh: reads the
# SessionStart payload on stdin, prints {"additionalContext": "..."} when the session
# starts inside a git repo under ~/Code, nothing otherwise. Always exits 0.
# Mute: touch ~/.claude/.no-standards-inject

set -uo pipefail
[ -f "$HOME/.claude/.no-standards-inject" ] && exit 0
command -v jq >/dev/null 2>&1 || exit 0

cwd=$(jq -r '.cwd // empty' 2>/dev/null)
[ -z "$cwd" ] && exit 0
root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || exit 0
case "$root" in "$HOME/Code/"*) ;; *) exit 0 ;; esac

layers=$(python3 "$HOME/.claude/scripts/standards/standards.py" detect "$root" 2>/dev/null) || exit 0
[ -z "$layers" ] && exit 0
names=$(printf '%s\n' "$layers" | awk '{print $1}' | paste -sd ',' - | sed 's/,/, /g')

msg="Standards for this repo: ${names}. Rows and reasons: ~/.claude/conventions/project-standards.md. Before calling work here done, run: python3 ~/.claude/scripts/standards/standards.py audit ${root} (it lists what passes, what fails and what to check by hand). The standard is a floor, not a ceiling."
jq -n --arg m "$msg" '{additionalContext: $m}'
exit 0

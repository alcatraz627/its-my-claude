#!/usr/bin/env bash
# 27-notices.sh: tells a running session a message the owner wrote to every agent, and asks once about
# this project's leftovers that passed their date.
#
# Says nothing when there is nothing new for this session. The words and the memory of what each session
# has heard live in scripts/pol/notices.py. Mute: touch ~/.claude/.no-notices
cat >/dev/null 2>&1
exec python3 "$HOME/.claude/scripts/pol/notices.py" hook-prompt

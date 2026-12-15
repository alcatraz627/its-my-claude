#!/usr/bin/env bash
# 26-leans.sh: tells a running session the owner's leans when they have changed since it last heard them.
#
# Says nothing when the list is empty or unchanged. The words, the timing and the memory of what each
# session has heard live in scripts/pol/leans.py. Mute: touch ~/.claude/.no-leans
cat >/dev/null 2>&1
exec python3 "$HOME/.claude/scripts/pol/leans.py" hook-prompt

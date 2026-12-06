#!/usr/bin/env bash
# 39-owner-signals.sh: when the owner's words mean something should be captured
# now (a concern about a build, and later others), tell the agent what to record.
#
# The signals live as data in ~/.claude/scripts/owner-signals/signals.json; this
# file only hands the prompt over. Guide: ~/.claude/features/owner-signals.md
# Mute: touch ~/.claude/.no-owner-signals
set -uo pipefail
[ -f "$HOME/.claude/.no-owner-signals" ] && exit 0
exec python3 "$HOME/.claude/scripts/owner-signals/signals.py" match

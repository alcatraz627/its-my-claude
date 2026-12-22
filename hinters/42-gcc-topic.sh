#!/usr/bin/env bash
# 42-gcc-topic.sh: when the owner says "gcc" and a kind of work, hand the agent that
# topic's guides, parts and checks before it starts.
#
# The topics live as data in ~/.claude/scripts/gcc-topic/topics.json; this file only hands
# the prompt over. Guide: ~/.claude/features/gcc-topic.md
# Mute: touch ~/.claude/.no-gcc-topic
set -uo pipefail
[ -f "$HOME/.claude/.no-gcc-topic" ] && exit 0
prompt=$(cat)
# Most prompts never name the gcc: skip the Python start for them.
case "$prompt" in *[gG][cC][cC]*|*std::claude*) ;; *) exit 0 ;; esac
printf '%s' "$prompt" | python3 "$HOME/.claude/scripts/gcc-topic/topics.py" match

#!/usr/bin/env bash
# Holds a Codex seat's merges to the same gate Claude's go through: who may merge the
# repo, and whether the pull request is clear. Codex runs each guard as `bash <file>`,
# so this passes the tool call on to gcc-gh.
input=$(cat)
case "$input" in *"pr merge"*|*"pr"*"merge"*) ;; *) exit 0 ;; esac
printf '%s' "$input" | GCC_GH_MERGE_ONLY=1 python3 "$(dirname "${BASH_SOURCE[0]}")/gcc-gh" hook

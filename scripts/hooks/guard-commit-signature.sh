#!/bin/bash
# Hard gate: nothing an agent sends to GitHub carries an AI signature or any
# claude.ai link, and no bypassing the git-level check.
#
# Blocks, when the text carries a Claude trailer (Co-Authored-By Claude,
# Claude-Session, Generated with Claude Code) or any claude.ai string:
#   - git commit: the command text (message flags) and any -F/--file message file
#   - git push: the messages and added lines of every commit no remote has yet
#   - gh pr/issue create|edit|comment|review|merge, gh release create|edit, and
#     gh api writes: the command text and every body file it names
#     (--body-file, -F, --input, field=@file)
# Also blocks --no-verify/-n on commits, which would skip the commit-msg hook
# that enforces the same ban inside git (migration 0040; owner ruling
# 2026-07-28: hard block, not silent strip). Owner ruling 2026-12-01: any
# GitHub action by Claude with claude.ai in what it pushes is blocked.
#
# Out of scope by construction: commits created server-side (GitHub API,
# squash-merge) and text an Actions workflow writes on GitHub's side.
# Mute (owner only): touch ~/.claude/.no-commit-signature-gate

set -uo pipefail
[ -f "$HOME/.claude/.no-commit-signature-gate" ] && exit 0

input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
[ -n "$cmd" ] || exit 0

is_commit=0; is_gh=0; is_push=0
printf '%s' "$cmd" | rg -q 'git[^|;&]*\bcom''mit\b' && is_commit=1
printf '%s' "$cmd" | rg -q 'git[^|;&]*\bpush\b' && is_push=1
printf '%s' "$cmd" | rg -q -e 'gh[^|;&]*\b(pr|issue)\b[^|;&]*\b(create|edit|comment|review|merge)\b' \
  -e 'gh[^|;&]*\brelease\b[^|;&]*\b(create|edit)\b' -e 'gh[^|;&]*\bapi\b' && is_gh=1
[ "$is_commit" = "1" ] || [ "$is_gh" = "1" ] || [ "$is_push" = "1" ] || exit 0

block() {
  # Counted so the no-attribution mod can be judged against it, week by week.
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook commit-signature --action block --heeded unknown >/dev/null 2>&1 || true
  jq -n --arg r "$1" '{decision: "block", reason: $r}'
  exit 0
}

SIG=(-e 'Co-.uthored-.y:.{0,20}Claude' -e 'Claude-Session:' -e 'Generated with .?Claude Code' -e 'claude\.ai')
HOW="The owner bans AI signatures and any claude.ai link in everything sent to GitHub, in every repo (rules/git.md; owner ruling 2026-12-01). Delete those lines and rerun."

# The files a command reads its message or body from, resolved against the command's working folder.
body_files() {
  printf '%s' "$cmd" | rg -o -e '--body-file[ =]("[^"]+"|'"'"'[^'"'"']+'"'"'|\S+)' -e '--input[ =]("[^"]+"|\S+)' -e '--notes-file[ =]("[^"]+"|\S+)' \
    -e '--file[ =]("[^"]+"|\S+)' -e '\s-F\s+("[^"]+"|\S+)' -e '=@("[^"]+"|\S+)' 2>/dev/null \
    | sed -E 's/^(--body-file|--input|--file|--notes-file)[ =]//; s/^[[:space:]]*-F[[:space:]]+//; s/^.*=@//; s/^["'"'"']//; s/["'"'"']$//'
}

if printf '%s' "$cmd" | rg -q "${SIG[@]}"; then
  block "The command text carries an AI signature or a claude.ai link. $HOW"
fi

if [ "$is_commit" = "1" ] || [ "$is_gh" = "1" ]; then
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    case "$f" in /*|~*) p="${f/#\~/$HOME}" ;; -) continue ;; *) p="${cwd:-.}/$f" ;; esac
    if [ -f "$p" ] && rg -q "${SIG[@]}" "$p"; then
      block "The body file $p carries an AI signature or a claude.ai link. $HOW"
    fi
  done < <(body_files)
fi

if [ "$is_push" = "1" ]; then
  dir=$(printf '%s' "$cmd" | rg -o 'git\s+-C\s+("[^"]+"|\S+)' | head -1 | sed -E 's/^git[[:space:]]+-C[[:space:]]+//; s/^"//; s/"$//')
  dir=${dir:-${cwd:-.}}
  if git -C "$dir" rev-parse --git-dir >/dev/null 2>&1; then
    if git -C "$dir" log --branches --not --remotes --format=%B 2>/dev/null | rg -q "${SIG[@]}"; then
      block "A commit about to be pushed from $dir has an AI signature or a claude.ai link in its message. $HOW Reword it with a new commit or an amend before it is pushed."
    fi
    if git -C "$dir" log --branches --not --remotes -p --format= 2>/dev/null | rg '^\+' | rg -q 'claude\.ai'; then
      block "A commit about to be pushed from $dir adds a line containing claude.ai. $HOW Remove the line in a new commit before pushing."
    fi
  fi
fi

if [ "$is_gh" = "1" ] && printf '%s' "$cmd" | rg -q ' \x{2014} '; then
  block "PR body carries a connective em-dash. PR descriptions are docs register (rules/audience-aware-writing.md): owner budget is zero. Reword and rerun."
fi

if [ "$is_commit" = "1" ] && printf '%s' "$cmd" | rg -q -e 'commit[^|;&]*--no-verify' -e 'commit[^|;&]*\s-n\b' -e 'commit[^|;&]*\s-[a-zA-Z]*n[a-zA-Z]*\s'; then
  block "git commit with --no-verify/-n skips the commit-msg hook that enforces the no-AI-signature ban (migration 0040). Rerun without --no-verify. If a repo's own hooks are the obstacle, fix the message or ask the owner: bypassing the gate is not available."
fi

exit 0

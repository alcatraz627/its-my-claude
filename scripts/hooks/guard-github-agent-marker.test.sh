#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Suite for guard-github-agent-marker.sh: a real gh posting command without the
# owner's marker is refused, and a file, echo, commit message or heredoc that
# merely NAMES such a command is not. GUARD_UNDER_TEST points it at a mutated
# copy (the copy must sit in scripts/hooks/ so it finds shell-scan.py).
set -uo pipefail
HOOK="${GUARD_UNDER_TEST:-$(cd "$(dirname "$0")" && pwd)/guard-github-agent-marker.sh}"
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; }

MARKER='> Generated via a 🤖 on @someone machine (_v-auth, Dec 11, 2026 21:58 IST_)'
OLD_MARKER='> Generated via a 🤖 on @someone machine (_he got lazy_)'

# rc 2 is the hook's block; anything else is a pass
rc_of() { jq -nc --arg c "$1" '{tool_name:"Bash", tool_input:{command:$c}, cwd:"/tmp"}' | bash "$HOOK" >/dev/null 2>&1; echo $?; }
blocked() { [ "$(rc_of "$1")" = 2 ] && ok "BLOCKED: ${1:0:70}" || bad "not blocked: ${1:0:70}"; }
allowed() { [ "$(rc_of "$1")" != 2 ] && ok "allow: ${1:0:70}" || bad "blocked (should pass): ${1:0:70}"; }

# Real posts without the marker
blocked 'gh pr comment 12 --body "looks good"'
blocked 'gh issue comment 4 --body "thanks"'
blocked 'gh pr create --title t --body "text"'
blocked 'gh api repos/o/r/issues/1/comments -X POST -f body=hello'
blocked 'bash -c "gh pr comment 12 --body hi"'
blocked 'cd repo && gh pr comment 12 --body hi'

# Real posts with the marker pass
allowed "gh pr comment 12 --body \"$MARKER
text\""
# A retired joke phrase no longer names the agent and the time
blocked "gh pr comment 12 --body \"$OLD_MARKER
text\""

# A pull request opened with no description has no text to attribute
allowed 'gh pr create --title t --body ""'
allowed "gh pr create --title t --body=''"
allowed 'gh pr create --title t -b ""'
blocked 'gh pr create --title t --body "" && gh pr comment 1 --body hi'
blocked 'gh pr create --title t --body "" --body "text"'
blocked 'gh pr create --title t --body "$(cat notes.md)"'
blocked 'gh pr create --title t --body "$BODY"'
blocked 'gh pr create --title t --body "" --body-file notes.md'
blocked 'gh pr comment 12 --body ""'

# Reads and non-comment gh commands pass
allowed 'gh pr view 12'
allowed 'gh api repos/o/r/pulls/1'

# Mentions: the words appear, no gh command runs
allowed "cat > /tmp/t.py <<'EOF'
gh pr create --title t --body x
gh pr comment 1 --body y
gh api repos/o/r/issues/1/comments -X POST -f body=z
EOF"
allowed 'echo "run gh pr create --title t --body x later"'
allowed 'git commit -m "docs: explain gh pr comment usage --body"'
allowed "rg 'gh pr create' scripts/"
allowed "cat <<'EOF' > notes.md
Use gh pr comment 3 --body to post.
EOF"

# A body file gets the line from the hook, and the call runs
T=$(mktemp -d); trap 'trash "$T" 2>/dev/null' EXIT
count() { grep -c 'Generated via a 🤖 on @[^ ]* machine (_[^,]*, [A-Z][a-z][a-z] ' "$1"; }
stamped() { # <label> <file> <command>
  local rc; rc=$(rc_of "$3")
  [ "$rc" = 0 ] && [ "$(count "$2")" = 1 ] && ok "stamped: $1" || bad "not stamped: $1 (rc $rc)"
}
untouched() { # <label> <file> <command>
  local was rc; was=$(cat "$2"); rc=$(rc_of "$3")
  [ "$rc" = 2 ] && [ "$(cat "$2")" = "$was" ] && ok "blocked, file untouched: $1" || bad "changed or passed: $1 (rc $rc)"
}
printf 'Opening words.\n\n## Next\n' > "$T/pr.md"
stamped "pr create" "$T/pr.md" "gh pr create --title t --body-file '$T/pr.md'"
[ "$(sed -n 1p "$T/pr.md")" = "Opening words." ] && sed -n 3p "$T/pr.md" | grep -q '^> Generated' && [ "$(sed -n 5p "$T/pr.md")" = "## Next" ] \
  && ok "the line sits under the opening words" || bad "the line is in the wrong place"
stamped "a second run adds nothing" "$T/pr.md" "gh pr create --title t --body-file '$T/pr.md'"
printf '%s\n' "$OLD_MARKER" "text" > "$T/old.md"
stamped "a wrong bracket is replaced" "$T/old.md" "gh pr comment 12 -F $T/old.md"
grep -q 'he got lazy' "$T/old.md" && bad "the retired phrase is still there" || ok "the retired phrase is gone"
for order in "$MARKER|$OLD_MARKER" "$OLD_MARKER|$MARKER"; do
  printf '%s\n\n%s\n\n%s\n' "${order%%|*}" "${order##*|}" "text" > "$T/double.md"
  stamped "two lines become one" "$T/double.md" "gh pr comment 12 -F $T/double.md"
  [ "$(grep -c 'Generated via' "$T/double.md")" = 1 ] && [ "$(sed -n 3p "$T/double.md")" = text ] && ok "only one line is left" || bad "a second line or a gap is left"
done
allowed "gh pr comment 12 --body \"$MARKER
$MARKER
text\""
printf '```\na\n\nb\n```\n' > "$T/code.md"
stamped "gh api body=@file" "$T/code.md" "gh api repos/o/r/issues/1/comments -X POST -F body=@$T/code.md"
[ "$(sed -n 3p "$T/code.md")" = '```' ] && ok "a code block opening is left whole" || bad "a code block was split"
printf 'text\n' > "$T/two.md"
untouched "another command in the call" "$T/two.md" "echo new > $T/two.md && gh pr comment 1 --body-file $T/two.md"
untouched "inline text beside a file" "$T/two.md" "gh pr comment 1 --body hi --body-file $T/two.md"
untouched "a path the shell builds" "$T/two.md" "gh pr comment 1 --body-file \"\$D/two.md\""
git -C "$T" init -q; git -C "$T" add two.md
untouched "a file git tracks" "$T/two.md" "gh pr comment 1 --body-file $T/two.md"

echo "---- pass=$pass fail=$fail"
[ $fail -eq 0 ]

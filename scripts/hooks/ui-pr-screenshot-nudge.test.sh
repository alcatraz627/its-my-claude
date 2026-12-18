#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Checks when the UI pull request screenshot hook refuses a call (a UI diff whose
# description has no image and no stated reason), when it only reminds, and when it
# stays quiet.
# Run: bash ~/.claude/scripts/hooks/ui-pr-screenshot-nudge.test.sh
set -uo pipefail

HOOK="${HOOK_UNDER_TEST:-$(cd "$(dirname "$0")" && pwd)/ui-pr-screenshot-nudge.sh}"
T=$(mktemp -d)
export HOME_REAL="$HOME"
FAKE="$T/home"
mkdir -p "$FAKE/.claude"
pass=0 fail=0

git_in() { git -C "$1" -c user.email=t@t -c user.name=t "${@:2}" >/dev/null 2>&1; }
# repo NAME FILE...: a repo on main with one commit, then a branch that adds each FILE
repo() {
  local d="$T/$1"; shift
  mkdir -p "$d"
  git -C "$d" init -q -b main
  echo base > "$d/README.md"
  git_in "$d" add -A; git_in "$d" commit -m base
  git_in "$d" checkout -b feature
  for f in "$@"; do mkdir -p "$d/$(dirname "$f")"; echo x > "$d/$f"; done
  git_in "$d" add -A; git_in "$d" commit -m change
  echo "$d"
}
UI=$(repo ui src/pages/home.html)
DOCS=$(repo docs notes/readme.md)
TESTS=$(repo tests src/pages/home.test.tsx)
COMP=$(repo comp src/components/list.js)
UTIL=$(repo util src/lib/util.js)

# run SID DIR COMMAND [EXTRA_ENV...]: the hook's output for a Bash call
run() {
  local sid=$1 dir=$2 cmd=$3; shift 3
  jq -cn --arg s "$sid" --arg d "$dir" --arg c "$cmd" '{session_id:$s, cwd:$d, tool_name:"Bash", tool_input:{command:$c}}' \
    | env HOME="$FAKE" "$@" bash "$HOOK"
}
ok() { pass=$((pass+1)); echo "ok   $1"; }
no() { fail=$((fail+1)); echo "FAIL $1: got '$2'"; }
refuses() { if [[ "$2" == *'"permissionDecision":"deny"'* ]]; then ok "$1"; else no "$1" "$2"; fi; }
# reminds: says something, and the call still runs
reminds() { if [[ "$2" == *additionalContext* && "$2" != *permissionDecision* ]]; then ok "$1"; else no "$1" "$2"; fi; }
quiet() { if [ -z "$2" ]; then ok "$1"; else no "$1" "$2"; fi; }
has() { if [[ "$2" == *"$3"* ]]; then ok "$1"; else no "$1" "'$3' not in $2"; fi; }

# A pull request with a UI diff and a bare description is refused, every time.
out=$(run c1 "$UI" 'gh pr create --fill')
refuses "gh pr create on a UI diff with no screenshot is refused" "$out"
has "it names the line that passes without one" "$out" "Screenshots: none, <reason>"
has "it says to crop to what changed" "$out" "not the full page"
has "it gives the table rule and the limit" "$out" "Two to 6 go in a table"
has "it names the host, not a commit to the repo" "$out" "clanky-host"
has "it points at the guide" "$out" "conventions/pr-screenshots.md"
refuses "a retry with nothing added is refused again" "$(run c1 "$UI" 'gh pr create --fill')"
refuses "gh with -R before the subcommand still counts" "$(run c3 "$UI" 'gh -R versable-git/demo pr create --fill')"
refuses "a command later in a chain counts" "$(run c4 "$UI" 'git push && gh pr create --fill')"
refuses "--base main resolves the base" "$(run c5 "$UI" 'gh pr create --base main --fill')"
refuses "plain JS in a components folder counts" "$(run d3 "$COMP" 'gh pr create --fill')"

# What lets it through: an image, or the line that says why there is none.
quiet "a body with a markdown image passes" "$(run e5 "$UI" 'gh pr create --body "Before ![shot](https://x.test/a.png)"')"
quiet "a body with an img tag passes" "$(run e5b "$UI" 'gh pr create --body "<img src=\"https://x.test/a\" width=600>"')"
quiet "a body that links an image file passes" "$(run e6 "$UI" 'gh pr create --body "see https://x.test/shot.png"')"
printf 'Changes\n\n![home](https://x.test/home.png)\n' > "$T/body.md"
quiet "a body file with an image passes" "$(run e7 "$UI" "gh pr create --body-file $T/body.md")"
printf 'Changes only\n' > "$T/plain.md"
refuses "a body file with no image is refused" "$(run e8 "$UI" "gh pr create --body-file $T/plain.md")"
quiet "the none line with a reason passes" "$(run w1 "$UI" 'gh pr create --body "Screenshots: none, a refactor with nothing visible changed"')"
quiet "the pending line with a reason passes" "$(run w2 "$UI" 'gh pr create --body "Screenshots: pending, the image host needs a sign-in"')"
refuses "the none line with no reason is refused" "$(run w3 "$UI" 'gh pr create --body "Screenshots: none"')"

# More images than a reviewer will read gets a reminder, not a refusal.
seven=$(printf '![s](https://x.test/%s.png) ' 1 2 3 4 5 6 7)
out=$(run n1 "$UI" "gh pr create --body \"$seven\"")
reminds "seven images gets a reminder to trim" "$out"
has "it names the count and the limit" "$out" "carries 7 images; the limit a reviewer will read is 6"
quiet "six images passes quietly" "$(run n2 "$UI" "gh pr create --body \"${seven% *\!*}\"")"

# Diffs with no screen in them, and commands that open no pull request.
quiet "a docs-only diff stays quiet" "$(run d1 "$DOCS" 'gh pr create --fill')"

# --head names a branch that is not checked out here (a worktree branch opened from another folder).
MIX=$(repo mix notes/readme.md)
git_in "$MIX" checkout -b ui-work main
mkdir -p "$MIX/src/pages"; echo x > "$MIX/src/pages/home.html"
git_in "$MIX" add -A; git_in "$MIX" commit -m ui
git_in "$MIX" checkout feature
refuses "--head names the pull request's branch, not the one checked out" "$(run k1 "$MIX" 'gh pr create --head ui-work --base main --fill')"
quiet "and a docs branch named by --head stays quiet" "$(run k2 "$UI" 'gh pr create --head main --base main --fill')"
quiet "a test file under pages stays quiet" "$(run d2 "$TESTS" 'gh pr create --fill')"
quiet "plain JS elsewhere stays quiet" "$(run d4 "$UTIL" 'gh pr create --fill')"
quiet "a command that is not a pull request stays quiet" "$(run e1 "$UI" 'git status')"
quiet "gh pr view stays quiet" "$(run e2 "$UI" 'gh pr view 12')"
quiet "a quoted mention is not a command" "$(run e3 "$UI" 'git commit -m "wip; gh pr create later"')"
quiet "a single-quoted mention after a chain mark is not a command" "$(run e4 "$UI" "echo 'a && gh pr create'")"

# A stand-in gh: `pr diff` and `api` list the changed files, `pr view` gives the description.
fake_gh() {  # NAME FILE: a gh whose pull request changes FILE and whose body is $GH_BODY
  cat > "$T/$1" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *number,state,body*) jq -cn --arg b "\${GH_BODY:-}" '{number:7, state:"OPEN", body:\$b}' ;;
  *"pr view"*) printf '%s\n' "\${GH_BODY:-}" ;;
  *) echo $2 ;;
esac
EOF
  chmod +x "$T/$1"
}
fake_gh gh-ui src/views/list.vue
fake_gh gh-docs docs/guide.md

# An edit that rewrites the body is held to the same rule; one that leaves it alone only reminds.
refuses "gh pr edit 12 --body on a UI pull request is refused" "$(run f1 "$DOCS" 'gh pr edit 12 --body x' UI_PR_NUDGE_GH="$T/gh-ui")"
quiet "and a docs pull request is not, whatever this checkout holds" "$(run f2 "$UI" 'gh pr edit 12 --body x' UI_PR_NUDGE_GH="$T/gh-docs")"
quiet "an unreadable gh stays quiet" "$(run f3 "$UI" 'gh pr edit 12 --body x' UI_PR_NUDGE_GH="$T/no-such-gh")"
out=$(run f4 "$UI" 'gh pr edit 12 --title "New title"' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="Reworks the list")
reminds "a title edit on a bare UI pull request gets a reminder" "$out"
quiet "once per pull request in a session" "$(run f4 "$UI" 'gh pr edit 12 --title "Again"' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="Reworks the list")"
quiet "a title edit stays quiet when the description already has an image" "$(run f5 "$UI" 'gh pr edit 12 --title "New title"' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="![list](https://x.test/list.png)")"

# The GitHub MCP create and update pull request tools follow the same rule. The call carries
# owner, repo, head, base and the body as fields; a checkout of that repo answers locally,
# otherwise GitHub is asked.
git -C "$UI" remote add origin https://github.com/acme/demo.git
git -C "$DOCS" remote add origin https://github.com/acme/notes.git
runm() {  # SID DIR TOOL INPUT_JSON [EXTRA_ENV...]: the hook's output for an MCP call
  local sid=$1 dir=$2 tool=$3 in=$4; shift 4
  jq -cn --arg s "$sid" --arg d "$dir" --arg t "$tool" --argjson i "$in" '{session_id:$s, cwd:$d, tool_name:$t, tool_input:$i}' \
    | env HOME="$FAKE" "$@" bash "$HOOK"
}
CREATE=mcp__github__create_pull_request
UPDATE=mcp__github__update_pull_request
refuses "MCP create on a UI diff in this checkout is refused" "$(runm m1 "$UI" $CREATE '{"owner":"acme","repo":"demo","title":"List","head":"feature","base":"main","body":"Reworks the list"}')"
quiet "MCP create with a docs-only diff stays quiet" "$(runm m2 "$DOCS" $CREATE '{"owner":"acme","repo":"notes","head":"feature","base":"main","body":"x"}')"
quiet "MCP create whose body carries an image passes" "$(runm m3 "$UI" $CREATE '{"owner":"acme","repo":"demo","head":"feature","base":"main","body":"![list](https://x.test/list.png)"}')"
quiet "MCP create with no head stays quiet" "$(runm m4 "$UI" $CREATE '{"owner":"acme","repo":"demo","base":"main","body":"x"}')"
quiet "MCP create with no owner stays quiet" "$(runm m5 "$UI" $CREATE '{"repo":"demo","head":"feature","base":"main","body":"x"}')"
quiet "another GitHub MCP tool stays quiet" "$(runm m6 "$UI" mcp__github__get_pull_request '{"owner":"acme","repo":"demo","pull_number":3}')"
refuses "MCP create for another repo asks GitHub, and a UI file there is refused" "$(runm m7 "$UI" $CREATE '{"owner":"other","repo":"app","head":"feature","base":"main","body":"x"}' UI_PR_NUDGE_GH="$T/gh-ui")"
refuses "gh -R another repo --head asks GitHub, and a UI file there is refused" "$(run k3 "$UI" 'gh pr create -R other/app --head feature --base main --fill' UI_PR_NUDGE_GH="$T/gh-ui")"
quiet "and a docs file there is not, whatever this checkout holds" "$(run k4 "$UI" 'gh pr create -R other/app --head feature --base main --fill' UI_PR_NUDGE_GH="$T/gh-docs")"
quiet "and a docs file there is not" "$(runm m8 "$UI" $CREATE '{"owner":"other","repo":"app","head":"feature","base":"main","body":"x"}' UI_PR_NUDGE_GH="$T/gh-docs")"
refuses "MCP update that rewrites the body of a UI pull request is refused" "$(runm m9 "$DOCS" $UPDATE '{"owner":"acme","repo":"demo","pull_number":12,"body":"x"}' UI_PR_NUDGE_GH="$T/gh-ui")"
quiet "MCP update whose body carries an image passes" "$(runm m10 "$DOCS" $UPDATE '{"owner":"acme","repo":"demo","pull_number":12,"body":"![a](https://x.test/a.png)"}' UI_PR_NUDGE_GH="$T/gh-ui")"
reminds "MCP update that leaves a bare body alone gets a reminder" "$(runm m12 "$DOCS" $UPDATE '{"owner":"acme","repo":"demo","pull_number":12,"title":"T"}' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="plain")"

# A push of UI changes to a pull request that already shows screenshots: they may be stale.
git init -q --bare "$T/remote.git"
PUSH=$(repo push src/pages/home.html)
git_in "$PUSH" remote add origin "$T/remote.git"
git_in "$PUSH" push -u origin feature
echo y > "$PUSH/src/pages/home.html"; git_in "$PUSH" commit -am restyle
out=$(run p1 "$PUSH" 'git push' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="![home](https://x.test/home.png)")
reminds "a push of UI changes to a pull request with screenshots gets a reminder" "$out"
has "it asks whether each image still shows the truth" "$out" "ask whether this push changes what is in the frame"
quiet "once per pushed commit" "$(run p1 "$PUSH" 'git push' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="![home](https://x.test/home.png)")"
quiet "a push to a pull request with no images stays quiet" "$(run p2 "$PUSH" 'git push' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="plain")"
echo z > "$PUSH/README.md"; git_in "$PUSH" push; git_in "$PUSH" commit -am docs
quiet "a push with no UI change stays quiet" "$(run p3 "$PUSH" 'git push' UI_PR_NUDGE_GH="$T/gh-ui" GH_BODY="![home](https://x.test/home.png)")"

quiet "no repo and no base stays quiet" "$(run g1 "$T" 'gh pr create --fill')"
quiet "bad input stays quiet" "$(printf 'not json' | env HOME="$FAKE" bash "$HOOK")"

touch "$FAKE/.claude/.no-ui-pr-screenshot-nudge"
quiet "the mute file silences it" "$(run h1 "$UI" 'gh pr create --fill')"
rm -f "$FAKE/.claude/.no-ui-pr-screenshot-nudge"
quiet "the one-shot off silences it" "$(run h2 "$UI" 'gh pr create --fill' UI_PR_SCREENSHOT_NUDGE_OFF=1)"
refuses "and it holds again once the mute is gone" "$(run h3 "$UI" 'gh pr create --fill')"

trash "$T" >/dev/null 2>&1
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]

#!/usr/bin/env bash
export HOOK_TEST=1  # keeps hooks fired here out of the live ledger
# Checks the word gcc-gh gives a pull request, and that a merge is held to it.
# GitHub is a stand-in script that prints fixture files, so nothing here touches the network.
# Run: bash ~/.claude/scripts/gcc-gh/gcc-gh.test.sh
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="${GCC_GH_UNDER_TEST:-$HERE/gcc-gh}"
T=$(mktemp -d)
pass=0 fail=0
HEAD=abc1234def5678900000000000000000000000ff

cat > "$T/gh" <<'EOF'
#!/usr/bin/env bash
[ -n "${FX_DOWN:-}" ] && exit 1
case "$*" in
  *comments*) cat "$FX/pr.json" ;;
  *statusCheckRollup*) cat "$FX/more.json" ;;
  *"--jq .url"*) cat "$FX/url" ;;
  *"pr checks"*) cat "$FX/checks.json"; exit 1 ;;
  *"run view"*) cat "$FX/log.txt" ;;
  *mergeCommit*) cat "$FX/merged.json" ;;
  *compare*) cat "$FX/compare" ;;
  *deployments*) cat "$FX/deploys.json" ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$T/gh"

# The fuller merge report, stood in for: it prints the fixture's ready.json, or no rows.
cat > "$T/ready.py" <<'EOF'
import os
path = os.path.join(os.environ.get("FX", ""), "ready.json")
print(open(path).read() if os.path.exists(path) else '{"checks": []}')
EOF
export GCC_GH_READY="$T/ready.py"
# The owner's Switchboard values, stood in for: pol.json holds what the owner has set.
printf '#!/usr/bin/env bash\ncat "%s/pol.json"\n' "$T" > "$T/pol.sh"
echo '{"policies": []}' > "$T/pol.json"
export GCC_GH_POL="$T/pol.sh"

# review SHA MODEL OUTCOME [FINDINGS_MD]: a Clanky review comment body
review() {
  printf '<!-- pr-claude:review -->\n## Clanky'"'"'s Review\n%s\n\n> [Clanky](https://x.test) · `%s` took 2m\n<!-- pr-claude:review:outcome=%s -->\n<!-- pr-claude:review:sha=%s -->\n' "${4:-Nothing to flag.}" "$2" "$3" "$1"
}
ONE_FINDING=$'### 🔴 1. app/x.ts:3 · save\nThe save drops the edit.'
# fx NAME COMMENT_BODY [jq edits to more.json]: a fixture folder for one PR
fx() {
  local d="$T/$1"; mkdir -p "$d"
  jq -n --arg h "$HEAD" --arg b "$2" '{state:"OPEN", isDraft:false, title:"Fix the save", headRefOid:$h, mergeable:"MERGEABLE",
      comments: (if $b == "" then [] else [{body:$b, author:{login:"clanky-gh"}}] end)}' > "$d/pr.json"
  jq -n '{mergeStateStatus:"CLEAN", reviewDecision:"", baseRefName:"main",
      statusCheckRollup:[{name:"Unit tests", status:"COMPLETED", conclusion:"SUCCESS"}]}' > "$d/more.json"
  [ -n "${3:-}" ] && { jq "$3" "$d/more.json" > "$d/more.tmp"; mv "$d/more.tmp" "$d/more.json"; }
  echo "$d"
}
CLEAN=$(fx clean "$(review abc1234 claude-opus-5-5 review.quiet_pass)")
GEMINI=$(fx gemini "$(review abc1234 gemini-3-pro review.quiet_pass)")
NOBODY=$(fx nobody "$(review abc1234 claude-opus-5-5 review.nobody_looked)")
FOUND=$(fx found "$(review abc1234 claude-opus-5-5 review.findings "$ONE_FINDING")")
STALE=$(fx stale "$(review 9999999 claude-opus-5-5 review.quiet_pass)")
BARE=$(fx bare "")
RED=$(fx red "$(review abc1234 claude-opus-5-5 review.quiet_pass)" '.statusCheckRollup += [{name:"Type check", status:"COMPLETED", conclusion:"FAILURE"}]')
BUSY=$(fx busy "$(review abc1234 claude-opus-5-5 review.quiet_pass)" '.statusCheckRollup += [{name:"Build", status:"IN_PROGRESS", conclusion:null}]')

# run FX ARGS...: gcc-gh against one fixture, with its own state folder
run() {
  local d=$1; shift
  env FX="$d" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_MUTE="$T/mute" "$BIN" "$@" 2>&1
}
ok() { pass=$((pass+1)); echo "ok   $1"; }
no() { fail=$((fail+1)); echo "FAIL $1: got '$2'"; }
# word NAME EXPECTED_WORD EXPECTED_EXIT FX REF
word() {
  local out code; out=$(run "$4" status "$5"); code=$?
  if [[ "$out" == *" $2"$'\n'* && "$code" -eq "$3" ]]; then ok "$1"; else no "$1" "exit $code: $out"; fi
}

word "a clean pass by a claude model on the head is CLEAR" CLEAR 0 "$CLEAN" winhere-pim#7
word "a clean pass by another model is no verdict" NO_VERDICT 1 "$GEMINI" winhere-pim#7
word "a review nobody finished is no verdict" NO_VERDICT 1 "$NOBODY" winhere-pim#7
word "a finding with no answer is open" FINDINGS_OPEN 1 "$FOUND" winhere-pim#7
word "a review of an older commit is stale" STALE_HEAD 1 "$STALE" winhere-pim#7
word "a versable PR Clanky never reviewed has no review" NO_REVIEW 1 "$BARE" winhere-pim#7
word "a failed check outranks a clean review" CHECKS_RED 1 "$RED" winhere-pim#7
word "a running check is not clear yet" CHECKS_RUNNING 1 "$BUSY" winhere-pim#7

mkdir -p "$T/state"
jq -cn '{pr:"versable-git/winhere-pim#8", sha:"abc1234", n:1, disposition:"fixed", reason:"fixed in abc"}' > "$T/state/ledger.jsonl"
word "a finding with a recorded answer is answered, exit 3" FINDINGS_ANSWERED 3 "$FOUND" winhere-pim#8
jq -cn '{pr:"versable-git/winhere-pim#9", sha:"abc1234", n:1, disposition:"will-fix", reason:"later"}' >> "$T/state/ledger.jsonl"
word "a promise to fix later leaves it open" FINDINGS_OPEN 1 "$FOUND" winhere-pim#9

# Outside the org Clanky reviews, GitHub's own review decision is the review.
word "elsewhere, no required review is clear" CLEAR 0 "$BARE" acme/app#3
APPROVED=$(fx approved "" '.reviewDecision = "APPROVED"')
word "elsewhere, an approval is clear" CLEAR 0 "$APPROVED" acme/app#3
ASKED=$(fx asked "" '.reviewDecision = "CHANGES_REQUESTED"')
word "elsewhere, requested changes are open findings" FINDINGS_OPEN 1 "$ASKED" acme/app#3
CONFLICT=$(fx conflict "")
jq '.mergeable = "CONFLICTING"' "$CONFLICT/pr.json" > "$CONFLICT/pr.tmp"; mv "$CONFLICT/pr.tmp" "$CONFLICT/pr.json"
word "a conflict with the base is named" CONFLICT 1 "$CONFLICT" acme/app#3

BIG=$(fx big "")
jq '.changedFiles = 120 | .additions = 9000' "$BIG/pr.json" > "$BIG/pr.tmp"; mv "$BIG/pr.tmp" "$BIG/pr.json"
big=$(run "$BIG" status acme/app#3); small=$(run "$CONFLICT" status acme/app#3)
if [[ "$big" == *"large PR: /pr-scour 3 --repo acme/app before review"* && "$small" != *"pr-scour"* ]]; then ok "a large open PR is offered a scour, a small one is not"; else no "scour offer" "big: $big | small: $small"; fi

THREADS=$(fx threads "$(review abc1234 claude-opus-5-5 review.quiet_pass)")
jq -n '{checks:[{status:"blocks", check:"Open threads", text:"2 review threads are unresolved."},
                {status:"blocks", check:"Clanky review", text:"covered by the review reading"},
                {status:"warns", check:"Target branch", text:"a warning stops nothing"}]}' > "$THREADS/ready.json"
out=$(run "$THREADS" status winhere-pim#7); code=$?
if [[ "$out" == *" BLOCKED"$'\n'* && "$out" == *"Open threads: 2 review threads are unresolved."* && "$out" != *"covered by"* && "$code" -eq 1 ]]; then ok "a blocker only the fuller report sees is BLOCKED, by name"; else no "fuller report blocker" "exit $code: $out"; fi

out=$(env FX_DOWN=1 FX="$CLEAN" PR_REVIEW_GATE_GH="$T/gh" "$BIN" status winhere-pim#7 2>&1); code=$?
if [[ "$code" -eq 4 && "$out" == *"gh auth status"* ]]; then ok "an unreadable GitHub exits 4, never a word, and says what to try"; else no "an unreadable GitHub exits 4" "exit $code: $out"; fi
out=$(run "$CLEAN" status winhere-pim#7 --json)
if [ "$(printf '%s' "$out" | jq -r '.word + " " + .parts.review.word')" = "CLEAR CLEAR" ]; then ok "--json carries the word and each reading"; else no "--json" "$out"; fi

# The verbs that read more of a PR. Other orgs are used so no Versable tool on this machine is called.
jq -n '[{name:"Unit tests", bucket:"fail", link:"https://github.com/acme/app/actions/runs/55/job/9"},
        {name:"Build", bucket:"pass", link:""}, {name:"Deploy preview", bucket:"pending", link:""}]' > "$RED/checks.json"
printf 'job\tstep\tAssertionError: expected 3 to be 4\njob\tstep\tTest Files  1 failed\n' > "$RED/log.txt"
out=$(run "$RED" ci acme/app#3); code=$?
if [[ "$code" -eq 1 && "$out" == *"CHECKS_RED: 1 failed, 1 running, 1 passed"* && "$out" == *"expected 3 to be 4"* ]]; then ok "ci names the failed check and shows the end of its log"; else no "ci" "exit $code: $out"; fi

out=$(run "$FOUND" review acme/app#3); code=$?
if [[ "$code" -eq 1 && "$out" == *"review FINDINGS_OPEN"* && "$out" == *"The save drops the edit."* ]]; then ok "review gives the word and each finding"; else no "review" "exit $code: $out"; fi
out=$(run "$FOUND" review acme/app#3 start)
if [[ "$out" == *"gh pr edit"*"--add-reviewer"* ]]; then ok "review start, with no bot for the org, says how to ask a person"; else no "review start" "$out"; fi

jq -n '{state:"MERGED", mergeCommit:{oid:"feedfacefeedfacefeedfacefeedfacefeedface"}}' > "$CLEAN/merged.json"
jq -n '[{environment:"production", sha:"0000000aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", created_at:"2026-12-01T00:00:00Z"}]' > "$CLEAN/deploys.json"
out=$(run "$CLEAN" deploy acme/app#3)
if [[ "$out" == *"production: 0000000"* && "$out" == *"UNKNOWN: merge commit feedfac is in no deployment"* ]]; then ok "deploy never calls a merged commit live unless a deployment carries it"; else no "deploy unknown" "$out"; fi
jq -n '[{environment:"production", sha:"feedfacefeedfacefeedfacefeedfacefeedface", created_at:"2026-12-04T00:00:00Z"}]' > "$CLEAN/deploys.json"
out=$(run "$CLEAN" deploy acme/app#3)
if [[ "$out" == *"merge commit feedfac is DEPLOYED in: production"* ]]; then ok "and says so when one does"; else no "deploy live" "$out"; fi

# What the running service says it serves, from the table's live rows. A file stands in for the service.
LIVEFX="$T/livefx"; cp -R "$CLEAN" "$LIVEFX"; jq -n '[]' > "$LIVEFX/deploys.json"
jq --arg u "file://$T/served.json" '.live = {"acme/app": [{env:"production", url:$u}]}' "$HERE/checks.json" > "$T/live.json"
live() { env FX="$LIVEFX" PR_REVIEW_GATE_GH="$T/gh" GCC_GH_TABLE="$T/live.json" "$BIN" deploy acme/app#3 --json 2>&1 | jq -r '.live + " " + (.served[0].commit // .served[0].error)'; }
echo '{"commit":"feedfac"}' > "$T/served.json"
if [ "$(live)" = "DEPLOYED feedfac" ]; then ok "a service serving the merge commit makes it DEPLOYED"; else no "served equals merge" "$(live)"; fi
echo '{"commit":"1111111"}' > "$T/served.json"; echo ahead > "$LIVEFX/compare"
if [ "$(live)" = "DEPLOYED 1111111" ]; then ok "so does one serving a later commit that includes it"; else no "served is ahead" "$(live)"; fi
echo behind > "$LIVEFX/compare"
if [ "$(live)" = "NOT_YET 1111111" ]; then ok "a service still on an older commit is NOT_YET"; else no "served is behind" "$(live)"; fi
trash "$T/served.json" >/dev/null 2>&1
if [[ "$(live)" == "UNKNOWN not reachable"* ]]; then ok "a service that cannot be reached is UNKNOWN, never NOT_YET"; else no "service down" "$(live)"; fi

# The merge gate, alone: a table holding only the rows gcc-gh makes itself.
jq '.checks |= map(select(.run | not))' "$HERE/checks.json" > "$T/merge.json"
# hook FX COMMAND [ENV...]: what the hook says for a Bash call (both streams), then
# "exit=2" on a refusal. A refusal is exit 2 with its words on stderr.
hook() {
  local d=$1 cmd=$2 out code; shift 2
  out=$(jq -cn --arg c "$cmd" --arg d "$T" '{session_id:"s1", cwd:$d, tool_name:"Bash", tool_input:{command:$c}}' \
    | env FX="$d" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_MUTE="$T/mute" \
        GCC_GH_TABLE="$T/merge.json" "$@" "$BIN" hook 2>&1); code=$?
  printf '%s' "$out"
  [ "$code" -ne 0 ] && printf '\nexit=%s' "$code"
}
held() { if [[ "$2" == *"exit=2" && "$2" == *"$3"* ]]; then ok "$1"; else no "$1" "$2"; fi; }
quiet() { if [ -z "$2" ]; then ok "$1"; else no "$1" "$2"; fi; }
noted() { if [[ "$2" == *additionalContext* && "$2" != *"exit="* && "$2" == *"$3"* ]]; then ok "$1"; else no "$1" "$2"; fi; }

quiet "a clear PR in a repo agents may merge goes through" "$(hook "$CLEAN" 'gh pr merge 7 -R versable-git/slack-automation --squash')"
held "a clear PR in a repo the owner merges is held" "$(hook "$CLEAN" 'gh pr merge 7 -R versable-git/winhere-pim --squash')" "the owner merges versable-git/winhere-pim"
held "a PR that is not clear is held, with its word" "$(hook "$FOUND" 'gh pr merge 7 -R versable-git/slack-automation')" "its status is FINDINGS_OPEN, not CLEAR"
held "a PR named by URL is found" "$(hook "$FOUND" 'gh pr merge https://github.com/versable-git/slack-automation/pull/7 --squash')" "FINDINGS_OPEN"
echo "https://github.com/versable-git/slack-automation/pull/7" > "$FOUND/url"
held "a bare gh pr merge asks GitHub which PR the checkout is" "$(hook "$FOUND" 'gh pr merge --squash')" "FINDINGS_OPEN"
quiet "a clear PR outside any listed org goes through" "$(hook "$APPROVED" 'gh pr merge 3 -R acme/app')"
quiet "a command that merges nothing stays quiet" "$(hook "$FOUND" 'gh pr view 7 -R versable-git/slack-automation')"
quiet "a quoted mention is not a merge" "$(hook "$FOUND" 'git commit -m "then gh pr merge 7 -R versable-git/slack-automation"')"
quiet "an unreadable GitHub does not hold the merge" "$(hook "$FOUND" 'gh pr merge 7 -R versable-git/slack-automation' FX_DOWN=1)"

# The owner's recorded words let one head through, and the note says so.
out=$(run "$FOUND" allow merge slack-automation#7 --because "merge it, the finding is a nit")
if [[ "$out" == recorded:* ]]; then ok "allow records the owner's words"; else no "allow records" "$out"; fi
noted "a held merge goes through once the owner's words are recorded" "$(hook "$FOUND" 'gh pr merge 7 -R versable-git/slack-automation')" "merge it, the finding is a nit"
out=$(run "$FOUND" allow merge slack-automation#7 --because "ok"); code=$?
if [ "$code" -eq 2 ]; then ok "allow refuses a go-ahead with no words in it"; else no "allow refuses" "exit $code: $out"; fi

# A general go from earlier does not outrank narrower words said later about this repo.
typed() { : > "$T/typed.jsonl"; for row in "$@"; do jq -cn --argjson t "${row%%|*}" --arg d "${row#*|}" '{timestamp:$t, display:$d}' >> "$T/typed.jsonl"; done; }
export GCC_GH_TYPED="$T/typed.jsonl"
typed "1000|go on all, feel free to merge prs if needed" "2000|do also have a PR for extractor and jegs ready"
out=$(run "$FOUND" allow merge versable-git/extractor-webserver#7 --because "feel free to merge prs if needed"); code=$?
if [[ "$code" -ne 0 && "$out" == *"have a PR for extractor and jegs ready"* ]]; then ok "later words asking only for a ready PR hold a general go"; else no "later narrower words" "exit $code: $out"; fi
out=$(run "$FOUND" allow merge versable-git/extractor-webserver#7 --because "feel free to merge prs if needed" --still "that ask was for the other PR, already open")
if [[ "$out" == recorded:* ]]; then ok "a stated reason lets it through"; else no "--still" "$out"; fi
out=$(run "$FOUND" allow merge versable-git/walmart-mvp#7 --because "feel free to merge prs if needed")
if [[ "$out" == recorded:* ]]; then ok "a repo the later words do not name is unaffected"; else no "other repo" "$out"; fi
typed "1000|have a PR for extractor ready" "2000|ok merge the extractor one"
out=$(run "$FOUND" allow merge versable-git/extractor-webserver#7 --because "ok merge the extractor one")
if [[ "$out" == recorded:* ]]; then ok "a go said after the narrower words stands"; else no "newer go" "$out"; fi
: > "$T/typed.jsonl"

# Codex runs only the merge rows of this gate; its other guards are its own.
codex() { jq -cn --arg c "$1" '{tool_name:"Bash", tool_input:{command:$c}, session_id:"s"}' | FX="$CLEAN" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_MUTE="$T/mute" GCC_GH_TABLE="$T/merge.json" bash "$HERE/merge-only.sh" 2>&1; echo "exit=$?"; }
held "a Codex seat's merge in a repo the owner merges is held" "$(codex 'gh pr merge 7 -R versable-git/winhere-pim --squash')" "the owner merges versable-git/winhere-pim"
if [ "$(codex 'gh pr view 7')" = "exit=0" ]; then ok "a Codex command that merges nothing passes"; else no "codex passes" "$(codex 'gh pr view 7')"; fi

# Levels come from the table: nudge says it and lets the call run, off says nothing.
jq '.checks |= map(.level = "nudge")' "$T/merge.json" > "$T/nudge.json"
noted "at nudge the merge runs with a note" "$(hook "$RED" 'gh pr merge 7 -R versable-git/slack-automation' GCC_GH_TABLE="$T/nudge.json")" "CHECKS_RED"
jq '.checks |= map(.level = "off")' "$T/merge.json" > "$T/off.json"
quiet "at off the gate says nothing" "$(hook "$RED" 'gh pr merge 7 -R versable-git/winhere-pim' GCC_GH_TABLE="$T/off.json")"

# Rows that hand the call to a script. Each stand-in speaks one of the ways a hook can.
stub() { printf '#!/usr/bin/env bash\n%s\n' "$2" > "$T/$1"; chmod +x "$T/$1"; }
stub deny 'echo "{\"hookSpecificOutput\":{\"hookEventName\":\"PreToolUse\",\"permissionDecision\":\"deny\",\"permissionDecisionReason\":\"the title has no tag\"}}"'
stub exit2 'echo "the body is a wall of text" >&2; exit 2'
stub decision 'echo "{\"decision\":\"block\",\"reason\":\"pushing to main is off\"}"'
stub note 'echo "{\"hookSpecificOutput\":{\"hookEventName\":\"PreToolUse\",\"additionalContext\":\"seven images is a lot\"}}"'
stub crash 'exit 1'
stub rewrite 'jq -c "{hookSpecificOutput:{hookEventName:\"PreToolUse\",permissionDecision:\"allow\",updatedInput:(.tool_input | .command += \" --tagged\"),additionalContext:\"added a tag\"}}"'
stub saw 'jq -c "{hookSpecificOutput:{hookEventName:\"PreToolUse\",additionalContext:(\"saw: \" + .tool_input.command)}}"'
# rows 'ID SCRIPT LEVEL [WHEN]' ...: a table of script rows, in order
rows() {
  local spec id script lvl when list='[]'
  for spec in "$@"; do
    read -r id script lvl when <<<"$spec"
    list=$(jq -c --arg id "$id" --arg run "$T/$script" --arg lvl "$lvl" --arg when "${when:-}" \
      '. + [{id:$id, moment:"pr", level:$lvl, what:"x", run:$run, tools:"^Bash$"} + (if $when == "" then {} else {when:$when} end)]' <<<"$list")
  done
  jq -n --argjson c "$list" '{checks:$c}' > "$T/rows.json"
}
rows 'push.main decision block'
held "a script that answers decision:block holds the call" "$(hook "$CLEAN" 'git push origin main' GCC_GH_TABLE="$T/rows.json")" "pushing to main is off"
rows 'pr.title deny block' 'gh.prose exit2 block' 'pr.shots note block'
out=$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")
held "two refusals come back as one refusal" "$out" "2 checks hold this call"
if [[ "$out" == *"1. [pr.title] the title has no tag"* && "$out" == *"2. [gh.prose] the body is a wall of text"* ]]; then ok "naming each check and its reason, a JSON deny and an exit 2 alike"; else no "naming each" "$out"; fi
if [[ "$out" == *"seven images is a lot"* ]]; then ok "with the notes kept beside them"; else no "notes kept" "$out"; fi
rows 'pr.title deny nudge' 'pr.shots note block'
out=$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")
noted "a refusal at nudge becomes a note and the call runs" "$out" "(a reminder, the call still runs) the title has no tag"
rows 'pr.title deny off' 'gh.crash crash block'
quiet "an off row never runs, and a script that crashes says nothing" "$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")"
rows 'pr.title rewrite block' 'pr.saw saw block'
out=$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")
if [[ "$(printf '%s' "$out" | jq -r '.hookSpecificOutput.updatedInput.command')" == "gh pr create --fill --tagged" ]]; then ok "a script's rewrite of the call is passed on"; else no "rewrite passed on" "$out"; fi
if [[ "$out" == *"saw: gh pr create --fill --tagged"* ]]; then ok "and the next check sees the rewritten call"; else no "next sees rewrite" "$out"; fi
rows 'pr.title deny block \bgh\b'
quiet "a row's when pattern keeps it off unrelated commands" "$(hook "$CLEAN" 'ls -la' GCC_GH_TABLE="$T/rows.json")"
held "and on for the ones it names" "$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")" "gcc-gh [pr.title]: the title has no tag"

# The owner's switch wins over the table's level, in both directions.
rows 'pr.title deny block'
echo '{"policies": [{"key": "gh.pr_title", "value": "off"}]}' > "$T/pol.json"
quiet "a check the owner switched off says nothing" "$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")"
rows 'pr.title deny nudge'
echo '{"policies": [{"key": "gh.pr_title", "value": "block"}]}' > "$T/pol.json"
held "a reminder the owner raised to block refuses" "$(hook "$CLEAN" 'gh pr create --fill' GCC_GH_TABLE="$T/rows.json")" "the title has no tag"
echo '{"policies": []}' > "$T/pol.json"

# The switches Switchboard shows come from the table, and writing them is safe to repeat.
echo '[{"key":"git.commit","group":"Code"},{"key":"gh.stale","group":"Git and PRs"}]' > "$T/registry.json"
out=$(env GCC_GH_REGISTRY="$T/registry.json" "$BIN" registry --write); out=$(env GCC_GH_REGISTRY="$T/registry.json" "$BIN" registry --write)
want=$(jq '[.checks[] | select(.governed_by | not)] | length' "$HERE/checks.json")
got=$(jq '[.[] | select(.group == "Git and PRs")] | length' "$T/registry.json")
if [[ "$got" -eq "$want" && "$(jq -r '.[0].key' "$T/registry.json")" == "git.commit" && "$(jq '[.[] | select(.key == "gh.stale")] | length' "$T/registry.json")" -eq 0 ]]; then ok "registry --write replaces the group, keeps the rest, and repeats cleanly"; else no "registry write" "$got of $want: $out"; fi
drift=$(jq -r --slurpfile reg "$HOME/.claude/policy/registry.json" '.checks[] | select(.governed_by | not) | ("gh." + (.id | gsub("\\."; "_"))) as $k | .level as $l | select(([$reg[0][] | select(.key == $k and .default == $l)] | length) == 0) | $k' "$HERE/checks.json")
quiet "every switchable check has its switch in the real Switchboard registry" "$drift"

# One check, asked for by name, for a script or a CI step that is not a hook.
rows 'pr.title deny block' 'pr.shots note block'
out=$(env GCC_GH_TABLE="$T/rows.json" "$BIN" check pr.title -- gh pr create --fill 2>&1); code=$?
if [[ "$code" -eq 1 && "$out" == *"refused [pr.title]: the title has no tag"* ]]; then ok "check NAME refuses with the reason, exit 1"; else no "check refuses" "exit $code: $out"; fi
out=$(env GCC_GH_TABLE="$T/rows.json" "$BIN" check pr.shots -- gh pr create --fill 2>&1); code=$?
if [[ "$code" -eq 0 && "$out" == *"pass [pr.shots]"* && "$out" == *"seven images is a lot"* ]]; then ok "check NAME passes with its note, exit 0"; else no "check passes" "exit $code: $out"; fi

# The rules that had no check. rule NAME DIR COMMAND [ENV...]: what the check says, then "exit=2" on a refusal.
rule() {
  local name=$1 dir=$2 cmd=$3 out code; shift 3
  out=$(jq -cn --arg c "$cmd" --arg d "$dir" '{session_id:"s1", cwd:$d, tool_name:"Bash", tool_input:{command:$c}}' \
    | env GCC_GH_VERSABLE="$T/ver" GCC_GH_BUDGET="$T/budget.sh" GCC_GH_REVIEWS="$T/reviews.jsonl" GCC_GH_REVIEW_RUNS="$T/runs.jsonl" "$@" python3 "$HERE/rules.py" "$name" 2>&1); code=$?
  printf '%s' "$out"
  [ "$code" -ne 0 ] && printf '\nexit=%s' "$code"
}
mkdir -p "$T/ver/demo" "$T/ver/_wt" "$T/other"
git -C "$T/ver/demo" init -q -b feature
git -C "$T/ver/demo" -c user.email=t@t -c user.name=t commit -q --allow-empty -m base
git -C "$T/ver/demo" remote add origin https://github.com/versable-git/demo.git
git -C "$T/other" init -q -b feature
git -C "$T/other" remote add origin https://github.com/acme/app.git
V="$T/ver/demo"

held "a force push is flagged by name" "$(rule destructive "$V" 'git push --force origin feature')" "a force push"
held "so is a hard reset" "$(rule destructive "$V" 'git reset --hard HEAD~1')" "a hard reset"
held "and closing a pull request" "$(rule destructive "$V" 'gh pr close 3')" "closing a pull request"
quiet "a plain push is not" "$(rule destructive "$V" 'git push origin feature --follow-tags')"
quiet "nor a quoted mention" "$(rule destructive "$V" 'git commit -m "never git push --force"')"

printf '#!/usr/bin/env bash\necho "actions-budget: ${LEFT:-10}%% left ($36 of $40, checked 0h ago); testing allowed"\n' > "$T/budget.sh"
held "a push in versable-git with 10% of the budget left is flagged" "$(rule budget "$V" 'git push origin feature')" "10% left"
quiet "with 80% left it is not" "$(rule budget "$V" 'git push origin feature' LEFT=80)"
quiet "a push in another org is not" "$(rule budget "$T/other" 'git push origin feature')"

held "a worktree in the Versable folder outside _wt is flagged" "$(rule worktree "$V" 'git worktree add -b topic ../demo-topic')" "_wt/demo-<topic>"
quiet "one under _wt is not" "$(rule worktree "$V" 'git worktree add -b topic ../_wt/demo-topic')"
quiet "one outside the Versable folder is not" "$(rule worktree "$T/other" 'git worktree add ../app-topic')"

held "a versable-git PR with no local review on record is flagged" "$(rule local-review "$V" 'gh pr create --fill')" "No local review of feature"
run_row() { jq -cn --arg ts "$(date +%Y-%m-%dT%H:%M:%S)" --arg o "$1" --arg h "$2" '{ts:$ts, lane:"codex", outcome:$o, head:$h}' > "$T/runs.jsonl"; }
run_row ok "$(git -C "$V" rev-parse HEAD)"
quiet "a review that ran on this commit is its own record" "$(rule local-review "$V" 'gh pr create --fill')"
run_row timeout "$(git -C "$V" rev-parse HEAD)"
held "one that gave no answer is not" "$(rule local-review "$V" 'gh pr create --fill')" "No local review of feature"
run_row ok 0000000000000000000000000000000000000000
held "nor is one of another commit" "$(rule local-review "$V" 'gh pr create --fill')" "No local review of feature"
jq -cn --arg ts "$(date +%Y-%m-%dT%H:%M:%S)" '{ts:$ts, lane:"codex", change:"demo feature", found:1}' > "$T/reviews.jsonl"
quiet "with one on record it is not" "$(rule local-review "$V" 'gh pr create --fill')"
quiet "a PR in another org is not" "$(rule local-review "$T/other" 'gh pr create --fill')"
held "--head and --repo name the branch and org, whatever is checked out here" "$(rule local-review "$T/other" 'gh pr create --repo versable-git/kit --head topic-x --fill')" "No local review of topic-x"

P="$T/pkg"
mkdir -p "$P"
git -C "$P" init -q -b main
printf 'kit' > "$P/kit-1.0.0.tgz"
git -C "$P" add kit-1.0.0.tgz
held "a commit that adds a package tarball is refused" "$(rule package-tarball "$P" 'git commit -m "vendor the kit"')" "kit-1.0.0.tgz"
git -C "$P" -c user.email=t@t -c user.name=t commit -q -m "a tarball from before the rule"
git -C "$P" rm -q kit-1.0.0.tgz
quiet "a commit that deletes one goes through" "$(rule package-tarball "$P" 'git commit -m "install the kit from the registry"')"
printf '{"dependencies": {"@acme/ui": "file:kit-1.0.0.tgz"}}' > "$P/package.json"
git -C "$P" add package.json
held "so is a package.json that installs a dependency from a tarball" "$(rule package-tarball "$P" 'git commit -m "pin"')" "file:...tgz dependency"
printf '{"dependencies": {"@acme/ui": "1.0.0"}}' > "$P/package.json"
git -C "$P" add package.json
quiet "a registry pin goes through" "$(rule package-tarball "$P" 'git commit -m "pin"')"
quiet "and a call that commits nothing is not read" "$(rule package-tarball "$P" 'git status')"
printf 'kit' > "$P/kit-2.0.0.tgz"
git -C "$P" add kit-2.0.0.tgz
held "a commit run with git -C from another folder reads that repo" "$(rule package-tarball "$T/other" "git -C $P commit -m vendor")" "kit-2.0.0.tgz"

said() { if [[ "$2" == *additionalContext* && "$2" != *"exit="* && "$2" == *"$3"* ]]; then ok "$1"; else no "$1" "$2"; fi; }
said "raw gh pr checks gets a pointer to gcc-gh ci, and is not held" "$(rule reach "$V" 'gh pr checks 7' GCC_GH_STATE="$T/gstate")" "gcc-gh ci <pr>"
quiet "once a session for that kind of call" "$(rule reach "$V" 'gh run view 55 --log-failed' GCC_GH_STATE="$T/gstate")"
said "a status read through gh pr view gets the status pointer" "$(rule reach "$V" 'gh pr view 7 --json mergeable,reviewDecision' GCC_GH_STATE="$T/gstate")" "gcc-gh status <pr>"
waits() {
  local model=$1 cmd=$2 extra=${3:-} out code
  jq -cn --arg m "$model" '{type:"assistant", message:{model:$m}}' > "$T/transcript.jsonl"
  out=$(jq -cn --arg c "$cmd" --arg t "$T/transcript.jsonl" "{session_id:\"s1\", cwd:\"$T\", tool_name:\"Bash\", transcript_path:\$t, tool_input:{command:\$c}} $extra" \
    | python3 "$HERE/rules.py" wait 2>&1); code=$?
  printf '%s' "$out"; [ "$code" -ne 0 ] && printf '\nexit=%s' "$code"
}
held "a Fable session that waits in the foreground on a review is refused, with the background way" "$(waits claude-fable-5-2 'gcc-gh review vg#42 wait')" "gcc-gh watch <pr>"
held "an Opus session that waits on checks is refused too" "$(waits claude-opus-5-5 'gcc-gh ci 114 --wait')" "run_in_background"
quiet "the same wait started in the background is let through" "$(waits claude-fable-5-2 'gcc-gh review vg#42 wait' '* {tool_input:{command:"gcc-gh review vg#42 wait", run_in_background:true}}')"
quiet "a Sonnet session may wait" "$(waits claude-sonnet-5-5 'gcc-gh review vg#42 wait')"
quiet "a seat may wait, whatever the transcript says" "$(waits claude-fable-5-2 'gcc-gh review vg#42 wait' '* {agent_id:"a1"}')"
quiet "reading a review is not waiting on one" "$(waits claude-fable-5-2 'gcc-gh review vg#42')"
quiet "other gh calls get nothing" "$(rule reach "$V" 'gh pr view 7 --json title' GCC_GH_STATE="$T/gstate")"
quiet "nor a call that already goes through gcc-gh" "$(rule reach "$V" 'gcc-gh ci 7; gh api repos/a/b/deployments' GCC_GH_STATE="$T/gstate")"

# The command line itself: help, flags, pipes and errors, as conventions/cli-tui-standard.md asks.
VERBS="status ci review deploy preflight tidy checks check allow registry hook"
h1=$("$BIN" -h); c1=$?; h2=$("$BIN" --help); c2=$?; h3=$("$BIN" help); c3=$?
if [[ "$c1$c2$c3" == 000 && "$h1" == "$h2" && "$h2" == "$h3" && "$h1" == "gcc-gh: "* && $(printf '%s\n' "$h1" | wc -l) -le 40 ]]; then ok "-h, --help and help print one page: name and purpose first, 40 lines at most"; else no "help" "$c1$c2$c3, $(printf '%s\n' "$h1" | wc -l) lines"; fi
listed=""; for v in $VERBS examples; do [[ "$h1" == *$'\n'"  $v"* ]] || listed="$listed $v"; done
quiet "help lists every command" "$listed"
if [[ "$("$BIN" -V)" =~ ^gcc-gh\ [0-9]+\.[0-9]+\.[0-9]+$ && $(grep -c '^VERSION = ' "$BIN") -eq 1 ]]; then ok "-V prints the name and a version written once"; else no "-V" "$("$BIN" -V)"; fi
bad=""
for v in $VERBS; do
  out=$("$BIN" "$v" -h 2>&1); [[ $? -eq 0 && "$out" == "gcc-gh $v: "* && "$out" == *EXAMPLES* ]] || bad="$bad $v:-h"
  [ "$("$BIN" help "$v" 2>&1)" = "$out" ] || bad="$bad $v:help"
  for flag in --nope -x; do
    out=$("$BIN" "$v" "$flag" 2>&1 </dev/null); [[ $? -eq 2 && "$out" == *"$flag"* && "$out" == *"gcc-gh $v -h"* ]] || bad="$bad $v:$flag"
  done
done
quiet "every command has its own help page, and refuses an unknown flag with exit 2" "$bad"
out=$("$BIN" --nope status 2>&1); code=$?
out2=$("$BIN" stauts 2>&1); code2=$?
if [[ "$code" -eq 2 && "$code2" -eq 2 && "$out2" == *"Commands: status, ci"* ]]; then ok "an unknown flag or command up front exits 2 and names the commands"; else no "unknown up front" "$code $code2: $out2"; fi
n=$("$BIN" examples | wc -l)
if [[ "$n" -ge 4 && "$n" -le 50 && "$("$BIN" examples review)" == *"start --go"* ]] && ! "$BIN" examples nope >/dev/null 2>&1; then ok "examples fits a screen, and takes one command's name"; else no "examples" "$n lines"; fi

echo "https://github.com/acme/app/pull/3" > "$CLEAN/url"
out=$(run "$CLEAN" status); code=$?
out2=$(run "$CLEAN" status 3)
if [[ "$code" -eq 0 && "$out" == "acme/app#3 @abc1234 CLEAR"* && "$out2" == "$out" && "$out" == *"next: gh pr merge https://github.com/acme/app/pull/3"* ]]; then ok "with no PR named it is this branch's, a bare number is this repo's, and the next command is given"; else no "status with no PR" "exit $code: $out / $out2"; fi
if [[ "$(run "$FOUND" status winhere-pim#7)" == *"next: gcc-gh review versable-git/winhere-pim#7"* ]]; then ok "an open finding points at the review command"; else no "next for findings" "$(run "$FOUND" status winhere-pim#7)"; fi
out=$(run "$CLEAN" status acme/app#3 acme/app#4 --json)
if [ "$(printf '%s' "$out" | jq -r 'length, .[0].next')" = $'2\ngh pr merge https://github.com/acme/app/pull/3 --match-head-commit '"$HEAD" ]; then ok "several PRs come back as a list, each with its next command"; else no "status of several" "$out"; fi
out=$(run "$CLEAN" status not-a-pr); code=$?
if [[ "$code" -eq 2 && "$out" == *"not a pull request"* && "$out" == *"usage: gcc-gh status"* ]]; then ok "something that is not a PR is a usage error that says what a PR looks like"; else no "bad pr" "exit $code: $out"; fi

bad=""
[ "$(run "$RED" ci acme/app#3 --json | jq -r '.word, .failed[0].name, (.failed[0].log | length > 0), .running[0]')" = $'CHECKS_RED\nUnit tests\ntrue\nDeploy preview' ] || bad="$bad ci"
[ "$(run "$FOUND" review acme/app#3 --json | jq -r '.word, .findings[0].n, .findings[0].answer')" = $'FINDINGS_OPEN\n1\nnull' ] || bad="$bad review"
[ "$(run "$CLEAN" deploy acme/app#3 --json | jq -r '.live, .carried_in[0]')" = $'DEPLOYED\nproduction' ] || bad="$bad deploy"
[ "$(run "$CLEAN" tidy "$HERE" --json | jq -r '.repo | length > 0')" = true ] || bad="$bad tidy"
[ "$(run "$CLEAN" checks --json | jq -r '.checks | length > 10')" = true ] || bad="$bad checks"
quiet "every listing has a --json form with the same facts" "$bad"
plain=$(run "$CLEAN" status acme/app#3 --plain)
if [[ "$plain" == "$(run "$CLEAN" status acme/app#3)" && "$plain$h1$("$BIN" examples)" != *$'\033'* ]]; then ok "--plain and a pipe carry no colour codes"; else no "--plain" "$plain"; fi

out=$(env FX_DOWN=1 FX="$CLEAN" PR_REVIEW_GATE_GH="$T/gh" "$BIN" status winhere-pim#7 2>/dev/null)
quiet "an error goes to stderr, and stdout stays empty for the pipe" "$out"
out=$(run "$RED" ci acme/app#3 --lines many); code=$?
if [[ "$code" -eq 2 && "$out" == *"whole number"* ]]; then ok "a count that is not a number is a usage error"; else no "--lines" "exit $code: $out"; fi
out=$(env FX="$RED" PR_REVIEW_GATE_GH="$T/gh" GCC_GH_CI_WAIT_S=1 GCC_GH_CI_POLL_S=0.2 "$BIN" ci acme/app#3 --wait 2>&1 >/dev/null); code=$?
if [[ "$code" -eq 1 && "$out" == *"waiting up to"* ]]; then ok "ci --wait waits inside the command, says so on stderr, and stops at its limit"; else no "ci --wait" "exit $code: $out"; fi
watch() { local d=$1; shift; env FX="$d" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_WATCH_EVERY_S=0.2 GCC_GH_WATCH_LIMIT_S=1 "$BIN" watch "$@" 2>&1; }
out=$(watch "$CLEAN" acme/app#3); code=$?
if [[ "$code" -eq 0 && "$(grep -c '^[0-9][0-9]:[0-9][0-9] acme/app#3 @abc1234 CLEAR: ' <<< "$out")" -eq 1 && "$out" == *"next: gh pr merge"* ]]; then ok "watch on a settled PR says its word once and exits as status"; else no "watch settled" "exit $code: $out"; fi
out=$(watch "$BUSY" acme/app#3); code=$?
if [[ "$code" -eq 1 && "$(grep -c '^[0-9][0-9]:[0-9][0-9] ' <<< "$out")" -eq 1 && "$out" == *"stopped watching"* && "$out" == *"CHECKS_RUNNING"* ]]; then ok "watch on a PR that keeps moving repeats nothing and stops at its limit, saying so"; else no "watch limit" "exit $code: $out"; fi
FLIP=$(fx flip "$(review abc1234 claude-opus-5-5 review.quiet_pass)" '.statusCheckRollup += [{name:"Build", status:"IN_PROGRESS", conclusion:null}]')
( sleep 0.5; cp "$CLEAN/more.json" "$FLIP/more.tmp"; mv "$FLIP/more.tmp" "$FLIP/more.json" ) &
out=$(env GCC_GH_WATCH_LIMIT_S=8 FX="$FLIP" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_WATCH_EVERY_S=0.2 "$BIN" watch acme/app#3 --json 2>&1); code=$?
wait
if [[ "$code" -eq 0 && "$(jq -r '.word' <<< "$out" | tr '\n' ' ')" == "CHECKS_RUNNING CLEAR " ]]; then ok "watch prints a line when the word changes and exits once the PR settles"; else no "watch change" "exit $code: $out"; fi
started=$SECONDS
out=$(env FX="$CLEAN" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_WATCH_EVERY_S=2.5 GCC_GH_WATCH_LIMIT_S=8 "$BIN" watch acme/app#3 2>&1); code=$?
if [[ "$code" -eq 0 && $((SECONDS - started)) -ge 2 ]]; then ok "watch calls a PR settled only after its word holds on a second read"; else no "watch second read" "exit $code after $((SECONDS - started))s: $out"; fi
NVBUSY=$(fx nvbusy "$(review abc1234 claude-opus-5-5 review.nobody_looked)" '.statusCheckRollup += [{name:"Build", status:"IN_PROGRESS", conclusion:null}]')
out=$(watch "$NVBUSY" acme/app#3); code=$?
if [[ "$code" -eq 1 && "$out" == *"stopped watching"* ]]; then ok "a check still running keeps the PR moving, whatever its headline word"; else no "watch part running" "exit $code: $out"; fi
mkdir -p "$T/gstate/started"
touch "$T/gstate/started/acme_app-3"
out=$(watch "$NOBODY" acme/app#3); code=$?
if [[ "$code" -eq 1 && "$out" == *"stopped watching"* ]]; then ok "no verdict right after review start is a review on its way, not a settled PR"; else no "watch start grace" "exit $code: $out"; fi
trash "$T/gstate/started/acme_app-3"
out=$(watch "$NOBODY" acme/app#3); code=$?
if [[ "$code" -eq 1 && "$out" != *"stopped watching"* && "$out" == *NO_VERDICT* ]]; then ok "with no review started, no verdict settles"; else no "watch no start" "exit $code: $out"; fi
out=$(env FX_DOWN=1 FX="$CLEAN" PR_REVIEW_GATE_GH="$T/gh" "$BIN" watch acme/app#3 2>&1); code=$?
if [[ "$code" -eq 4 ]]; then ok "watch on a PR that cannot be read fails at once, exit 4"; else no "watch unreadable" "exit $code: $out"; fi
out=$(watch "$BARE" winhere-pim#7); code=$?
if [[ "$code" -eq 1 && "$out" == *"stopped watching"* ]]; then ok "no review yet is a bot review on its way for the first minutes"; else no "watch auto grace" "exit $code: $out"; fi
out=$(env GCC_GH_AUTO_GRACE_S=0 FX="$BARE" PR_REVIEW_GATE_GH="$T/gh" PR_REVIEW_GATE_STATE="$T/state" GCC_GH_STATE="$T/gstate" GCC_GH_WATCH_EVERY_S=0.2 GCC_GH_WATCH_LIMIT_S=8 "$BIN" watch winhere-pim#7 2>&1); code=$?
if [[ "$code" -eq 1 && "$out" != *"stopped watching"* && "$out" == *NO_REVIEW* ]]; then ok "once the grace is over, a review nobody started settles the watch"; else no "watch no review settles" "exit $code: $out"; fi

# preflight: a repo's pull-request steps, the checks run on this Mac, the rest skipped with a reason.
R="$T/pfrepo"; mkdir -p "$R/.github/workflows"; git -C "$R" init -q
printf 'echo pass-one\n' > "$R/ok.sh"; printf 'echo broke-here; exit 3\n' > "$R/fail.sh"; printf 'touch ran-after\n' > "$R/after.sh"
cat > "$R/.github/workflows/ci.yml" <<'YML'
on: [pull_request]
jobs:
  verify:
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: echo ${{ github.sha }}
      - run: gh api repos/x
      - run: bash ok.sh
        env: {TOKEN: "${{ secrets.T }}"}
      - run: bash ok.sh
      - run: bash fail.sh
      - run: bash after.sh
YML
printf 'on: workflow_dispatch\njobs:\n  x:\n    steps:\n      - run: bash fail.sh\n' > "$R/.github/workflows/manual.yml"
out=$("$BIN" preflight "$R" --list --json)
got=$(jq -r '[.steps[] | (.skip // "run")] | join("|")' <<< "$out")
if [[ "$got" == "an install; this Mac keeps its own|needs CI's own variables|reaches outside the repo|needs CI's secrets|run|run|run" ]]; then ok "preflight --list runs only the local checks of pull-request workflows, each skip with its reason"; else no "preflight list" "$got"; fi
out=$(env GCC_GH_STATE="$T/gstate" "$BIN" preflight "$R" --plain); code=$?
if [[ "$code" -eq 1 && "$out" == *"pass"*"bash ok.sh"* && "$out" == *"FAIL"*"bash fail.sh"* && "$out" == *broke-here* && ! -e "$R/ran-after" ]]; then ok "preflight stops at the first failing check and shows the end of its output"; else no "preflight run" "exit $code: $out"; fi
printf 'echo fine\n' > "$R/fail.sh"
out=$(env GCC_GH_STATE="$T/gstate" "$BIN" preflight "$R" --plain); code=$?
if [[ "$code" -eq 0 && -e "$R/ran-after" && "$out" == *"3 check(s) pass"* ]]; then ok "preflight with every check green exits 0"; else no "preflight green" "exit $code: $out"; fi
mkdir -p "$T/noci"; git -C "$T/noci" init -q
out=$("$BIN" preflight "$T/noci"); code=$?
if [[ "$code" -eq 0 && "$out" == *"nothing to run"* ]]; then ok "preflight in a repo with no pull-request workflow says so and exits 0"; else no "preflight none" "exit $code: $out"; fi
echo '{broken' > "$T/broken.json"
out=$(env GCC_GH_TABLE="$T/broken.json" "$BIN" checks 2>&1); code=$?
out2=$(env GCC_GH_GATE="$T/absent.py" FX="$CLEAN" "$BIN" status acme/app#3 2>&1); code2=$?
if [[ "$code" -eq 1 && "$out" == *"$T/broken.json"* && "$code2" -eq 1 && "$out2" == *"$T/absent.py"* && "$out$out2" != *Traceback* ]]; then ok "a corrupt table or a missing helper is named in a sentence, never a traceback"; else no "broken files" "$code: $out / $code2: $out2"; fi
out=$(run "$FOUND" review acme/app#3 answer "1=nonsense:why"); code=$?
if [[ "$code" -eq 2 && "$out" == *"fixed|will-fix"* ]]; then ok "an answer with no such disposition is a usage error that lists the real ones"; else no "bad answer" "exit $code: $out"; fi

# The file that works out the word is shared with vg, byte for byte. vg's copy is checked when a vg checkout carries one.
VG_COPY="${GCC_GH_VG_PRSTAND:-$HOME/Code/Versable/vg/plugins/_prstand.py}"
if [ ! -f "$VG_COPY" ] || cmp -s "$HERE/prstand.py" "$VG_COPY"; then ok "the shared standing file matches vg's copy, where vg has one"; else no "prstand.py differs from vg's copy" "$VG_COPY"; fi
echo "# drift" | cat "$HERE/prstand.py" - > "$T/drifted.py"
if cmp -s "$HERE/prstand.py" "$T/drifted.py"; then no "a changed copy is told apart" "cmp saw no difference"; else ok "a copy that drifted is told apart"; fi

ln -s "$BIN" "$T/gcc-gh-link"
if "$T/gcc-gh-link" checks >/dev/null 2>&1; then ok "run through a symlink, it still finds its table"; else no "symlink" "exit $?"; fi

# The real table: every script it names exists, so a renamed hook cannot drop out silently.
missing=$(jq -r '.checks[] | select(.run) | .run | split(" ") | map(select(startswith("~") or startswith("/"))) | .[0]' "$HERE/checks.json" \
  | while read -r f; do [ -e "${f/#\~/$HOME}" ] || echo "$f"; done)
quiet "every script the real table names exists" "$missing"

touch "$T/mute"
quiet "the mute file silences the gate" "$(hook "$FOUND" 'gh pr merge 7 -R versable-git/slack-automation')"

trash "$T" >/dev/null 2>&1
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]

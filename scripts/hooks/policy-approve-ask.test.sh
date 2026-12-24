#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# policy-approve-ask.sh against a scratch policy store: an approved pick applies the
# change, anything else changes nothing.
set -uo pipefail
HOOK="$HOME/.claude/scripts/hooks/policy-approve-ask.sh"
POL="$HOME/.claude/scripts/pol/pol.sh"
T=$(mktemp -d)
export POL_ROOT="$T/policy" POL_REQUEST_DIR="$T" POL_SESSION="sess-1"
mkdir -p "$POL_ROOT"
cp "$HOME/.claude/policy/registry.json" "$POL_ROOT/registry.json"
printf '{"global":{},"projects":{}}\n' > "$POL_ROOT/policy.json"

pass=0 fail=0
check() { if [[ "$2" == *"$3"* ]]; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1"; echo "     got: ${2:0:240}"; fi; }

ask() {  # $1 options JSON array of labels, $2 picked label -> hook output
  jq -cn --argjson opts "$1" --arg pick "$2" '{tool_name:"AskUserQuestion", session_id:"sess-1",
    tool_input:{questions:[{question:"Allow it?", options:($opts | map({label:.}))}]},
    tool_response:{answers:{"Allow it?":$pick}}}' | bash "$HOOK"
}
request() { bash "$POL" request "$@"; }
code() { jq -r '.nonce' "$T/.policy-request-sess-1"; }
value() { bash "$POL" get git.push_main --cwd /tmp; }

out=$(request git.push_main allow --global)
check "request prints the option to offer" "$out" "Approve policy $(code): Push to main = allow (global)"
check "a request changes nothing by itself" "$(value)" "ask"

check "an unrelated question is ignored" "$(ask '["Yes","No"]' "Yes")" ""
check "and leaves the request pending" "$(code)" "$(code)"

c=$(code)
out=$(ask "[\"Approve policy $c: Push to main = allow (global)\", \"Approve policy $c: again\"]" "Approve policy $c: again")
check "two options carrying the code refuse" "$out" "exactly one"
check "and change nothing" "$(value)" "ask"

out=$(ask "[\"Approve policy $c: Push to main = allow (global)\", \"Leave it\"]" "Leave it")
check "a decline changes nothing" "$out" "did not approve"
check "the store is untouched" "$(value)" "ask"

request git.push_main allow --global >/dev/null; c=$(code)
out=$(ask "[\"Approve policy $c: Push to main = allow (global)\", \"Leave it\"]" "Approve policy $c: Push to main = allow (global)")
check "the owner's pick applies it" "$out" "the owner approved: git.push_main = allow (global)"
check "and the store now says allow" "$(value)" "allow"

request git.push_main block --global >/dev/null; c=$(code)
jq --argjson ts 1 '.ts = $ts' "$T/.policy-request-sess-1" > "$T/r" && mv "$T/r" "$T/.policy-request-sess-1"
out=$(ask "[\"Approve policy $c: x\", \"No\"]" "Approve policy $c: x")
check "an expired request does nothing" "$(value)" "allow"

check "an invalid value is refused at request time" "$(request git.push_main maybe --global 2>&1)" "invalid value"

# several changes in one pick
PLAN="$HOME/.claude/scripts/pol/policy_plan.py"
WHEN="$HOME/.claude/scripts/pol/when.py"
printf '{"global":{},"projects":{}}\n' > "$POL_ROOT/policy.json"
lines() { jq -r '.lines | join("\n")' "$T/.policy-request-sess-1"; }
pick() {  # $1 question text, $2 picked label
  jq -cn --arg q "$1" --arg l "Approve policy $(code): changes" --arg pick "$2" '{tool_name:"AskUserQuestion", session_id:"sess-1",
    tool_input:{questions:[{question:$q, options:[{label:$l},{label:"Leave it"}]}]}, tool_response:{answers:{($q):$pick}}}' | bash "$HOOK"
}
rows() { python3 "$WHEN" --json list | jq -r '[.rows[].about] | join(",")'; }
cat > "$T/plan.json" <<'JSON'
[["when","add","{\"id\":\"opus\",\"target\":\"appetite.claude.opus\",\"about\":\"Opus\",\"base\":\"more\"}"],
 ["when","add","--row","opus","{\"id\":\"tight\",\"value\":\"ask\",\"when\":{\"meter\":{\"id\":\"claude.week\",\"gt\":80}}}"],
 ["set","git.push_main","block"]]
JSON
python3 "$PLAN" request "$T/plan.json" >/dev/null
check "a plan is said in words made from its result" "$(lines)" "Opus: ask when Claude week above 80%; otherwise more (new)"
check "asking changes nothing" "$(value)/$(rows)." "ask/."
check "a question that leaves a change out applies nothing" "$(pick "Opus asks first" "Approve policy $(code): changes")" "did not say this change"
check "and the store is untouched" "$(value)/$(rows)." "ask/."
check "one pick applies every change" "$(pick "$(lines)" "Approve policy $(code): changes")" "the owner approved: Opus"
check "the setting and the rule are both there" "$(value)/$(rows)" "block/Opus"
printf '[["set","git.push_main","allow"]]' > "$T/plan.json"
python3 "$PLAN" request "$T/plan.json" >/dev/null
bash "$POL" set git.push_main ask --global >/dev/null
check "settings changed since the question refuse it" "$(pick "$(lines)" "Approve policy $(code): changes")" "changed after the question"
check "and keep what the owner set" "$(value)" "ask"
printf '[["set","git.push_main","allow"],["when","remove","nothing-here"]]' > "$T/plan.json"
check "a plan with a bad step is never asked about" "$(python3 "$PLAN" request "$T/plan.json" 2>&1)" "Unknown row"

# a rule put to sleep is part of what the owner agrees to
python3 "$WHEN" change opus --rule tight '{"when":{"meter":{"id":"claude.week","gt":70}}}' >/dev/null
printf '[["when","snooze","opus","--rule","tight","{\\"for_s\\":3600}"],["set","git.push_main","allow"]]' > "$T/plan.json"
check "a rule put to sleep is said, with its end" "$(python3 "$PLAN" show "$T/plan.json")" "ask when Claude week above 70%, asleep until $(date -v+1H '+%-d %b %Y')"

# a plan that fails half way undoes its own steps and nothing the owner did meanwhile
cat > "$T/half.py" <<'PY'
import json, os, sys
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import policy_plan as p
store, run, steps = p.root(), p.subprocess.run, []
plan = [["set", "git.push_main", "allow"], ["when", "off", "opus", "--rule", "tight"], ["when", "change", "opus", "--rule", "tight", '{"value":"less"}']]
def between(argv, **kw):
    steps.append(argv)
    if len(steps) == 3:   # the owner, in Switchboard, just before the last step
        run([sys.executable, str(p.HERE / "when.py"), "remove", "opus", "--rule", "tight"], env=p.clean_env(store), check=True, capture_output=True)
        run(["bash", str(p.HERE / "pol.sh"), "set", "slack.post", "block", "--global"], env=p.clean_env(store), check=True, capture_output=True)
    return run(argv, **kw)
p.subprocess.run = between
asked = os.path.join(os.environ["T"], "asked.json")
json.dump({"plan": plan, "lines": ["x"], "fingerprint": p.fingerprint(store)}, open(asked, "w"))
try:
    p.apply(asked)
except p.Refused as why:
    print(why)
PY
said=$(T="$T" python3 "$T/half.py" "$PLAN")
check "a plan that fails half way says so, and what it left" "$said" "Its other changes were put back; left as the owner set it meanwhile: Opus"
check "its own step is undone" "$(value)" "ask"
check "a rule the owner removed meanwhile stays removed" "$(jq -c '.rows[0].rules' "$POL_ROOT/when.json")" "[]"
check "and a setting they changed stays changed" "$(jq -r '.global["slack.post"].value' "$POL_ROOT/policy.json")" "block"

trash "$T" >/dev/null 2>&1
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]

#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Tests for named-next-work-stop.sh: a reply that ends on a "Doing now" section
# blocks once; a parked list, a sentence, and a continuing harness pass.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; HOOK="$HERE/named-next-work-stop.sh"
T=$(mktemp -d); export HOME="$T"; mkdir -p "$T/.claude"
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; }
tx() { # tx <file> <assistant text>
  : > "$1"
  jq -cn '{type:"user", message:{role:"user", content:"simple words please"}}' >> "$1"
  jq -cn --arg a "$2" '{type:"assistant", message:{role:"assistant", content:[{type:"text", text:$a}]}}' >> "$1"
}
run() { jq -cn --arg tp "$1" --arg s "sess-$2" --argjson a "${3:-false}" '{transcript_path:$tp, session_id:$s, stop_hook_active:$a}' | bash "$HOOK" 2>/dev/null; }
rm -f /tmp/claude-nextwork-sess-*

tx "$T/a.jsonl" $'Here is the list.\n\n**Doing now**\n- ask push-guard-7c\n- review the overnight closes\n- amend ADR-007\n'
out=$(run "$T/a.jsonl" a1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a bold Doing-now label at the end of the turn blocks" || bad "Doing now passed: $out"
printf '%s' "$out" | rg -q 'name the input it still lacks' && ok "the reason carries the precheck" || bad "reason lacks the precheck"
out=$(run "$T/a.jsonl" a1)
[ -z "$out" ] && ok "the same message is blocked once, then steps aside" || bad "blocked twice"
rm -f /tmp/claude-nextwork-sess-*
out=$(run "$T/a.jsonl" a1 true)
[ -z "$out" ] && ok "steps aside while the harness is continuing" || bad "blocked under stop_hook_active"

tx "$T/b.jsonl" $'## Next steps\n1. push\n2. review\n'
out=$(run "$T/b.jsonl" b1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a Next-steps heading blocks too" || bad "Next steps passed"

tx "$T/c.jsonl" $'**Doing now**\n- amend ADR-007\n\n**Waiting on**\n- push-guard-7c: the review shape (asked, msg-382b)\n'
out=$(run "$T/c.jsonl" c1)
[ -z "$out" ] && ok "a list that parks its items under waiting-on passes" || bad "parked list blocked"

tx "$T/d.jsonl" $'Next I will read the store, then the ADR, and the fix follows in this turn.'
out=$(run "$T/d.jsonl" d1)
[ -z "$out" ] && ok "the phrase inside a sentence is not a section" || bad "sentence blocked"

tx "$T/e.jsonl" $'All three landed; suites green.'
out=$(run "$T/e.jsonl" e1)
[ -z "$out" ] && ok "a plain done reply passes" || bad "plain reply blocked"

# The owner's waiting list sits above the agent's own section: the agent's items are not parked.
tx "$T/g.jsonl" $'## Waiting on you\n- the budget call\n\n## Next on my side\n1. the batch\n2. the release\n'
out=$(run "$T/g.jsonl" g1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a waiting list above the section does not park the agent's own items" || bad "waiting-on above the section let it pass"

# A closing line that says what comes next and hands the go back.
tx "$T/h.jsonl" $'Two things are open.\n\nI\'ll start item 1 next unless you\'d rather redirect.'
out=$(run "$T/h.jsonl" h1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a closing offer that hands the go back blocks" || bad "closing offer passed"
printf '%s' "$out" | rg -q 'hands the go back.*name the input it still lacks' && ok "the offer's reason names its shape and keeps the precheck" || bad "offer reason wrong: $out"

tx "$T/i.jsonl" $'I\'ll keep the old name unless you object, and that part is done.\n\nThe suite is green.\n\nNothing is open.\n\nAll pushed.'
out=$(run "$T/i.jsonl" i1)
[ -z "$out" ] && ok "the same words above the last three lines pass" || bad "an early mention blocked: $out"

# A choice already made is not work waiting on a go.
tx "$T/j.jsonl" $'Done: the timeout is now 30s.\n\nI\'ll keep the default retries unless you say otherwise.'
out=$(run "$T/j.jsonl" j1)
[ -z "$out" ] && ok "reporting a choice already made passes" || bad "a settled choice blocked: $out"

tx "$T/k.jsonl" $'The reviewer wrote:\n\n> I\'ll merge this unless you object.\n\nI replied with the numbers.'
out=$(run "$T/k.jsonl" k1)
[ -z "$out" ] && ok "someone else's quoted offer passes" || bad "a quoted line blocked: $out"

tx "$T/l.jsonl" $'Two files are left.\n\nI\'ll start with `foo.rs` unless you\'d rather redirect.'
out=$(run "$T/l.jsonl" l1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a filename before 'unless' does not hide the offer" || bad "a period hid the offer"

tx "$T/m.jsonl" $'## Next steps\n1. the batch\n\n**Waiting on**\n- the batch: your budget call\n\nI\'ll do the release unless you object.'
out=$(run "$T/m.jsonl" m1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a closing offer after a parked section still blocks" || bad "a parked section hid the closing offer"

runb() { jq -cn --arg tp "$1" --arg s "sess-$2" '{transcript_path:$tp, session_id:$s, background_tasks:[{status:"running", command:"cargo test"}]}' | bash "$HOOK" 2>/dev/null; }
out=$(runb "$T/h.jsonl" h2)
printf '%s' "$out" | rg -q 'background job is still running' && ok "a closing offer while its own job runs blocks as an idle wait (C7 ruling)" || bad "an offer over a running job passed: $out"
tx "$T/h3.jsonl" $'Two things are open.\n\nTell me whether to keep the test machine.\n\nI\'ll start item 1 next unless you\'d rather redirect.'
out=$(runb "$T/h3.jsonl" h3)
printf '%s' "$out" | rg -q 'background job is still running' && ok "a question about something else does not excuse work it could start (C22)" || bad "an offer beside a question passed: $out"

# The declared default: "If no reply: <action>" or "If no reply: hold, <why>" (D1, 2026-11-26).
export KEEPWARM_PY="$HERE/../keepwarm/keepwarm.py"
rm -f /tmp/claude-nextwork-sess-*
tx "$T/n.jsonl" $'Every suite passes. Nothing waits on you.\n\n**Still open:**\n- no real render has run through the page yet\n- nothing is committed\n'
out=$(run "$T/n.jsonl" n1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "'nothing waits on you' over open work blocks" || bad "nothing-waits passed: $out"
printf '%s' "$out" | rg -q 'If no reply' && ok "its reason names the declared-default line" || bad "reason lacks the If no reply line: $out"

tx "$T/o.jsonl" $'Every suite passes. Nothing waits on you.\n\n**Still open:**\n- the budget split\n\nIf no reply: hold, the budget split is yours to set.'
tx "$T/v.jsonl" $'Two things are open.\n\nI\'ll start item 1 next unless you\'d rather redirect.\n\nIf no reply: hold, item 1 spends about $30 and you set that budget.'
out=$(run "$T/o.jsonl" o1)
[ -z "$out" ] && ok "a declared hold with its reason passes" || bad "declared hold blocked: $out"

tx "$T/p.jsonl" $'Two items are open.\n\nIf no reply: hold'
out=$(run "$T/p.jsonl" p1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a bare hold with no reason blocks" || bad "bare hold passed"

tx "$T/q.jsonl" $'Suites are green on main.\n\nIf no reply: cut the release and post the notes.'
out=$(run "$T/q.jsonl" q1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a declared action with nothing asked blocks: do it now" || bad "declared action with no ask passed"
printf '%s' "$out" | rg -q 'asks the owner nothing' && ok "its reason says nothing was asked" || bad "declared-action reason wrong: $out"

tx "$T/r.jsonl" $'Which schema do you want, A or B?\n\nIf no reply: build on schema A.'
out=$(run "$T/r.jsonl" r1)
[ -z "$out" ] && ok "a question with a declared default passes" || bad "question plus default blocked: $out"

out=$(runb "$T/q.jsonl" q2)
[ -z "$out" ] && ok "a declared action while a job runs passes" || bad "declared action blocked while a job runs"

tx "$T/t.jsonl" $'Main is pushed with all four suites passing, but it is not released.\n\nI\'m waiting on the ui-flow and docs-targets seats.'
out=$(runb "$T/t.jsonl" t1)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "a reply waiting on seats with no declared default blocks, even while they run" || bad "waiting reply passed: $out"
printf '%s' "$out" | rg -q 'does not depend on' && ok "its reason asks for the work that does not depend on the wait" || bad "waiting reason wrong: $out"

# Replay regression (a0daccbc L3188): a plain wait on a build the next step needs.
# Since the C7 ruling it blocks once, then passes once the default is named.
tx "$T/t2.jsonl" $'Motion and rail are unverified and remain open. I\'m waiting on the motion build.'
out=$(runb "$T/t2.jsonl" t2)
printf '%s' "$out" | rg -q 'background job is still running' && ok "a plain wait on its own running build blocks once" || bad "a bare wait on a running build passed: $out"
out=$(runb "$T/t2.jsonl" t2)
[ -z "$out" ] && ok "the same reply a second time passes (once per message)" || bad "blocked the same wait twice: $out"
tx "$T/t3.jsonl" $'Motion and rail remain open. I\'m waiting on the motion build.\n\nIf no reply: verify motion when the build lands.'
out=$(runb "$T/t3.jsonl" t3)
[ -z "$out" ] && ok "a wait on a running build with its default named passes" || bad "a declared wait blocked: $out"
tx "$T/t4.jsonl" $'The build is running. Should the rail check use the staging data?'
out=$(runb "$T/t4.jsonl" t4)
[ -z "$out" ] && ok "a reply that asks the owner something while a job runs passes" || bad "a question over a running job blocked: $out"
# Deep work D1 (2026-12-21): idle behind its own job while a task of its own is
# pending. A declared default or a question does not excuse it; a blocked task does.
store() { # store <sid> <task json>...
  local d="$T/.claude/tasks/session-${1:0:8}"; rm -rf "$d"; mkdir -p "$d"; shift
  for j in "$@"; do printf '%s' "$j" > "$d/$(printf '%s' "$j" | jq -r .id).json"; done
}
tx "$T/i.jsonl" $'The build is running.\n\nIf no reply: verify motion when the build lands.'
store sess-i1 '{"id":"1","subject":"wire the rail","status":"completed","blockedBy":[]}' '{"id":"2","subject":"write the docs","status":"pending","blockedBy":[]}'
out=$(runb "$T/i.jsonl" i1)
printf '%s' "$out" | rg -q 'task #2 write the docs is pending' && ok "a declared wait over a pending task of its own blocks, naming the task" || bad "idle over a pending task passed: $out"
tx "$T/i2.jsonl" $'The build is running. Should the rail check use staging?'
store sess-i2 '{"id":"3","subject":"write the docs","status":"pending","blockedBy":[]}'
out=$(runb "$T/i2.jsonl" i2)
printf '%s' "$out" | rg -q 'task #3' && ok "a question to the owner does not excuse an idle pending task" || bad "question excused the idle task: $out"
store sess-i3 '{"id":"1","subject":"build","status":"in_progress","blockedBy":[]}' '{"id":"2","subject":"verify","status":"pending","blockedBy":["1"]}'
out=$(runb "$T/i.jsonl" i3)
[ -z "$out" ] && ok "a pending task blocked by an open one passes" || bad "blocked task fired: $out"
store sess-i4 '{"id":"2","subject":"ask the owner","status":"pending","blockedBy":[],"metadata":{"blocked":"owner answer"}}'
out=$(runb "$T/i.jsonl" i4)
[ -z "$out" ] && ok "a task marked blocked in metadata passes" || bad "metadata-blocked task fired: $out"
store sess-i5 '{"id":"1","subject":"build","status":"completed","blockedBy":[]}' '{"id":"2","subject":"verify","status":"pending","blockedBy":["1"]}'
out=$(runb "$T/i.jsonl" i5)
printf '%s' "$out" | rg -q 'task #2 verify' && ok "a task whose blocker is done counts as open" || bad "done blocker still held the task: $out"
store sess-i6 '{"id":"2","subject":"write the docs","status":"pending","blockedBy":[]}'
out=$(run "$T/r.jsonl" i6)
[ -z "$out" ] && ok "a pending task with no running job is not an idle wait" || bad "fired with no job: $out"

# A hold parks the session behind one answer while its own work could start.
store sess-k1 '{"id":"4","subject":"write the docs","status":"pending","blockedBy":[]}'
out=$(run "$T/o.jsonl" k1)
printf '%s' "$out" | rg -q 'ends on a hold while your own task #4 write the docs' && ok "a reasoned hold over an untouched task of its own blocks, naming the task" || bad "hold over an open task passed: $out"
out=$(run "$T/v.jsonl" k1)
[ -z "$out" ] && ok "a later hold in the same session does not name the same task again" || bad "the same task blocked twice: $out"
store sess-k2 '{"id":"4","subject":"read the result","status":"pending","blockedBy":[],"metadata":{"blocked":"6 January"}}' '{"id":"5","subject":"build","status":"in_progress","blockedBy":[]}'
out=$(run "$T/o.jsonl" k2)
[ -z "$out" ] && ok "a hold passes when its only pending task is marked blocked" || bad "hold over a blocked task fired: $out"

mkdir -p "$T/kw"; printf 'import sys\nsys.exit(0 if sys.argv[1] == "paused" else 1)\n' > "$T/kw/paused.py"
out=$(KEEPWARM_PY="$T/kw/paused.py" run "$T/a.jsonl" k3)
[ -z "$out" ] && ok "a session the owner paused may end with work open" || bad "blocked in a paused session: $out"

# The live false fire (2026-11-29): the harness listed an inbox watcher and finished
# sub-agents from before /clear as running. None is the agent's own shell job.
runs() { jq -cn --arg tp "$1" --arg s "sess-$2" '{transcript_path:$tp, session_id:$s, background_tasks:[
  {status:"running", command:"\"/Users/x/.claude/skills/claude-ipc\"/scripts/watch"},
  {status:"running", description:"Label shard 00"}, {status:"running", description:"Lens: waiting, half 1"}]}' | bash "$HOOK" 2>/dev/null; }
out=$(runs "$T/t2.jsonl" t6)
[ -z "$out" ] && ok "a watcher and stale sub-agents listed as running are not an idle wait" || bad "stale tasks blocked: $out"
out=$(runs "$T/h.jsonl" h3)
[ -z "$out" ] && ok "a closing offer over only stale tasks steps aside as before" || bad "offer over stale tasks blocked: $out"
out=$(runb "$T/t2.jsonl" t7)
printf '%s' "$out" | rg -q 'still running \(cargo test\)' && ok "the block names the shell job it saw" || bad "block does not name the job: $out"
tx "$T/t5.jsonl" $'Main is pushed and the docs are updated. Both suites pass.'
out=$(run "$T/t5.jsonl" t5)
[ -z "$out" ] && ok "a finished report with no job running still passes" || bad "a plain finished report blocked: $out"

tx "$T/u.jsonl" $'Main is pushed, not released.\n\nI\'m waiting on the ui-flow seat.\n\nIf no reply: cut the release now; the seat does not touch it.'
out=$(runb "$T/u.jsonl" u1)
[ -z "$out" ] && ok "a waiting reply with a declared default passes while the job runs" || bad "declared waiting reply blocked: $out"

out=$(run "$T/v.jsonl" v1)
[ -z "$out" ] && ok "a closing offer with a reasoned hold passes" || bad "offer with reasoned hold blocked: $out"

tx "$T/w.jsonl" $'All three landed and nothing waits on you. Nothing is left open.'
out=$(run "$T/w.jsonl" w1)
[ -z "$out" ] && ok "'nothing waits on you' with no open work passes" || bad "a finished report blocked: $out"

# Replay case C7 (16029950 L4196, owner: "Why did you stop?"). Owner ruling 2026-11-29:
# an idle wait on the agent's own live job blocks once.
tx "$T/c7.jsonl" $'That break run proves nothing, and I am discarding it.\n\nI rerun the five breaks as soon as the app suite, now rerunning in the background, comes back clean.'
out=$(runb "$T/c7.jsonl" c7)
printf '%s' "$out" | rg -q 'background job is still running' && ok "C7: an idle wait on its own live job blocks once" || bad "C7 passed: $out"

# Replay case C23 (cc59de35 L188, owner: "Next steps please, wow why did you wait").
tx "$T/c23.jsonl" $'I made the PNG and checked the render.\n\nThe image is wide and short, so Slack\'s preview will be small until someone clicks it. If you\'d rather it read well inline, I can redraw it top-to-bottom.'
out=$(run "$T/c23.jsonl" c23)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "C23: an 'if you'd rather, I can' closing offer blocks" || bad "C23 passed: $out"
tx "$T/c23b.jsonl" $'The PNG is done.\n\nI can redraw it top-to-bottom if you\'d like.'
out=$(run "$T/c23b.jsonl" c23b)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "an 'I can … if you'd like' closing offer blocks" || bad "trailing-condition offer passed: $out"
tx "$T/c23c.jsonl" $'The PNG is done.\n\nIf you\'d rather keep the old name, that works too; nothing else changes.'
out=$(run "$T/c23c.jsonl" c23c)
[ -z "$out" ] && ok "an 'if you'd rather' with no work offered passes" || bad "a no-offer preference blocked: $out"
tx "$T/c23d.jsonl" $'The PNG is done.\n\nIf you\'d rather it read well inline, I can redraw it top-to-bottom.\n\nIf no reply: hold, the layout is a taste call for you.'
out=$(run "$T/c23d.jsonl" c23d)
[ -z "$out" ] && ok "the same offer with a reasoned hold passes" || bad "offer with hold blocked: $out"

# Efficacy tuning (report 20261130-stop-gate-efficacy): three false-positive shapes.
tx "$T/x1.jsonl" $'The rail check is running in the background now.\n\nSay if you would rather use the staging data instead.'
out=$(runb "$T/x1.jsonl" x1)
[ -z "$out" ] && ok "an imperative ask ('Say if you would rather') counts as an ask while a job runs" || bad "imperative ask blocked: $out"
tx "$T/x1b.jsonl" $'The rail check is running in the background now.\n\nThe staging data could be used instead.'
out=$(runb "$T/x1b.jsonl" x1b)
printf '%s' "$out" | rg -q 'background job is still running' && ok "control: the same reply without the ask still blocks as an idle wait" || bad "control passed: $out"
tx "$T/x2.jsonl" 'warm'
out=$(runb "$T/x2.jsonl" x2)
[ -z "$out" ] && ok "a keep-warm 'warm' reply over a running job passes" || bad "warm reply blocked: $out"
tx "$T/x3.jsonl" $'Two options are drafted. The pick between A and B waits on you.\n\nIf no reply: hold'
out=$(run "$T/x3.jsonl" x3)
[ -z "$out" ] && ok "a bare hold whose previous line names what waits on the owner passes" || bad "hold after a named wait blocked: $out"

# MUTATION: without the short-reply skip, the 'warm' reply blocks again.
cp "$HERE/hook-common.sh" "$T/hook-common.sh"
M5="$T/mut5.sh"; sed 's/-lt 50 \]/-lt 0 ]/' "$HOOK" > "$M5"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/x2.jsonl" --arg s "sess-m5" '{transcript_path:$tp, session_id:$s, background_tasks:[{status:"running", command:"cargo test"}]}' | HOME="$T" KEEPWARM_PY="$KEEPWARM_PY" bash "$M5" 2>/dev/null)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "MUTATION: dropping the short-reply skip blocks 'warm' again (the skip is load-bearing)" || bad "short-skip mutant still passed: $out"
# MUTATION: without the imperative patterns, 'Say if you would rather' is no ask.
M6="$T/mut6.sh"; sed 's/|\\bsay (if|whether|which|when|the word)\\b//' "$HOOK" > "$M6"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/x1.jsonl" --arg s "sess-m6" '{transcript_path:$tp, session_id:$s, background_tasks:[{status:"running", command:"cargo test"}]}' | HOME="$T" KEEPWARM_PY="$KEEPWARM_PY" bash "$M6" 2>/dev/null)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "MUTATION: dropping the 'say if' pattern blocks the imperative ask again" || bad "imperative mutant still passed: $out"
# MUTATION: without the previous-line check, the bare hold blocks again.
M7="$T/mut7.sh"; sed 's/|only you'"'"' \&\& exit 0/|zzz'"'"' \&\& false/' "$HOOK" > "$M7"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/x3.jsonl" --arg s "sess-m7" '{transcript_path:$tp, session_id:$s}' | HOME="$T" KEEPWARM_PY="$KEEPWARM_PY" bash "$M7" 2>/dev/null)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "MUTATION: dropping the previous-line check blocks the hold again" || bad "prev-line mutant still passed: $out"

# Waits that looked fair and were not: each held by its own words, and its fair twin passes.
# <id> <text the reason must carry, or - to pass> <reply>
shape_case() {
  rm -f /tmp/claude-nextwork-sess-*
  tx "$T/z.jsonl" "$3"; out=$(run "$T/z.jsonl" "z$1")
  if [ "$2" = - ]; then [ -z "$out" ] && ok "fair wait passes: $4" || bad "fair wait held ($4): $out"
  else printf '%s' "$out" | rg -q -- "$2" && ok "empty wait held: $4" || bad "empty wait passed ($4): $out"; fi
}
shape_case 1 'go, word or review' $'The branch is built and its tests pass.\n\nIf no reply: hold, the merge waits for your go.' "a merge held for a go"
shape_case 2 - $'I still need your go for steps 2 to 9 on production.\n\nIf no reply: hold, everything left needs your go or your merges.' "a production step held for a go"
shape_case 3 'already answers' $'Should I add undo to the file moves? I recommend yes, each one can be taken back.\n\nIf no reply: hold, this changes the app.' "a question the reply answers"
shape_case 4 - $'Should the page be red or blue? I recommend blue.\n\nIf no reply: hold, the colour choice is yours.' "a named choice of taste"
shape_case 5 'does not touch' $'Which name do you want for the button?\n\nIf no reply: I fix the failing database test on the branch.' "own work left behind a question"
shape_case 6 - $'Do you want the parser split in two (option C)?\n\nIf no reply: I build C, writing the new script.' "a default that answers the question"
shape_case 7 'Looking changes nothing' $'The count looks too high to me this week. Want me to check the log for duplicates?' "asking to look something up"
shape_case 8 'being done now' $'The first half is in and its tests pass.\n\nI\'m finishing the second half now.' "work said to be under way at the end of a turn"
shape_case 9 'names its own next step' $'The first part is in and its tests pass.\n\nNext up is step 3, the importer.' "a next step waiting for a word"
rm -f /tmp/claude-nextwork-sess-*
tx "$T/z1.jsonl" $'The branch is built.\n\nIf no reply: hold, the merge waits for your go.'
tx "$T/z2.jsonl" $'The second branch is built too.\n\nIf no reply: hold, this merge waits for your go as well.'
run "$T/z1.jsonl" zo > /dev/null; out=$(run "$T/z2.jsonl" zo)
[ -z "$out" ] && ok "each way is held once in a session" || bad "held the same way twice: $out"
# MUTATION: with the reader gone, the held merge passes.
M8="$T/mut8.sh"; sed 's/halt_shapes\.py" /zzz.py" /' "$HOOK" > "$M8"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/z1.jsonl" --arg s "sess-m8" '{transcript_path:$tp, session_id:$s}' | HOME="$T" KEEPWARM_PY="$KEEPWARM_PY" bash "$M8" 2>/dev/null)
[ -z "$out" ] && ok "MUTATION: without halt_shapes.py the held merge passes (it is load-bearing)" || bad "shape mutant still blocked: $out"

# MUTATION: without the nothing-waits pattern, the 88339e91 shape passes again.
M3="$T/mut3.sh"; sed 's/nothing (else |here )?(waits|is waiting)/zzz-never/' "$HOOK" > "$M3"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/n.jsonl" --arg s "sess-m3" '{transcript_path:$tp, session_id:$s}' | HOME="$T" bash "$M3" 2>/dev/null)
[ -z "$out" ] && ok "MUTATION: dropping the nothing-waits pattern lets the halt through (the assertion above is load-bearing)" || bad "nothing-waits mutant still blocked: $out"
# MUTATION: with the parser unreachable, a reasoned hold no longer parks the reply.
rm -f /tmp/claude-nextwork-sess-*
out=$(KEEPWARM_PY=/nonexistent run "$T/o.jsonl" m4)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "MUTATION: without the shared parser the declared hold is not seen (the parser is load-bearing)" || bad "hold still passed with no parser"

# MUTATION: with the order rule removed, any waiting-on label parks everything again.
M2="$T/mut2.sh"; sed 's/\[ "\$wait_line" -gt "\$head_line" \]/true/' "$HOOK" > "$M2"; cp "$HERE/hook-common.sh" "$T/hook-common.sh" 2>/dev/null
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/g.jsonl" --arg s "sess-m2" '{transcript_path:$tp, session_id:$s}' | HOME="$T" bash "$M2" 2>/dev/null)
[ -z "$out" ] && ok "MUTATION: dropping the order rule lets the waiting list hide the section (the assertion above is load-bearing)" || bad "order-rule mutant still blocked"

touch "$T/.claude/.no-named-next-work-gate"
rm -f /tmp/claude-nextwork-sess-*
out=$(run "$T/a.jsonl" f1)
[ -z "$out" ] && ok "the mute file silences it" || bad "fired under mute"
rm -f "$T/.claude/.no-named-next-work-gate"

# Stale tail: the transcript's newest assistant row is an older message, the Stop
# input's last_assistant_message is the real reply, and the verdict follows the real one.
runm() { jq -cn --arg tp "$1" --arg s "sess-$2" --arg m "$3" '{transcript_path:$tp, session_id:$s, last_assistant_message:$m}' | bash "$HOOK" 2>/dev/null; }
rm -f /tmp/claude-nextwork-sess-*
tx "$T/s1.jsonl" 'All done, nothing is open.'
out=$(runm "$T/s1.jsonl" s1 $'Here is the list.\n\n**Doing now**\n- ask push-guard-7c\n')
printf '%s' "$out" | rg -q '"decision":"block"' && ok "stale tail: the real reply's Doing-now label blocks" || bad "stale tail hid the real reply: $out"
tx "$T/s2.jsonl" $'**Doing now**\n- ask push-guard-7c\n'
out=$(runm "$T/s2.jsonl" s2 'All done, nothing is open.')
[ -z "$out" ] && ok "stale tail: an old Doing-now row does not block a clean real reply" || bad "judged the old transcript row: $out"

# MUTATION: without the heading regex the hook is a no-op that reads as passing.
M="$T/mut.sh"; sed 's/doing now|doing next|next i will/zzz-never/' "$HOOK" > "$M"
rm -f /tmp/claude-nextwork-sess-*
out=$(jq -cn --arg tp "$T/a.jsonl" --arg s "sess-m1" '{transcript_path:$tp, session_id:$s}' | HOME="$T" bash "$M" 2>/dev/null)
[ -z "$out" ] && ok "MUTATION: dropping the heading pattern turns the block off (the assertion above is load-bearing)" || bad "mutant still blocked"

echo "---- pass=$pass fail=$fail"
trash "$T" 2>/dev/null || true
[ $fail -eq 0 ]

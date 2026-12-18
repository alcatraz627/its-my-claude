#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Tests for guard-structural-claim.sh.
#   1. lag: the claim is read from the Stop input's last_assistant_message, never the
#      one-message-stale transcript tail.
#   2. evidence: a claim naming a file or symbol passes only when a tool call this turn
#      touched it; the words in the reply never clear it.
# HOOK_UNDER_TEST=<path> runs the same cases against a mutated copy (mutation testing).
set -uo pipefail
HOOK="${HOOK_UNDER_TEST:-$(cd "$(dirname "$0")" && pwd)/guard-structural-claim.sh}"
T=$(mktemp -d)
export WARN_LOG_STORE="$T/warn.jsonl"
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; }
if [ -f "$HOME/.claude/.no-structural-claim-gate" ]; then echo "mute file present, test would pass vacuously"; exit 2; fi

BAD_REPLY='The `session_cache` layer is the source of truth for login state.'
CLEAN_REPLY="Nothing to report on that yet."

run() { # run <sid> <reply> <transcript-tail-reply>
  local tp="$T/$1.jsonl"
  { jq -nc '{type:"user", message:{role:"user", content:"how does login work?"}}'
    jq -nc --arg t "$3" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'; } > "$tp"
  jq -nc --arg s "$1" --arg m "$2" --arg tp "$tp" --arg cwd "$T" \
    '{session_id:$s, transcript_path:$tp, cwd:$cwd, last_assistant_message:$m}' | bash "$HOOK" 2>/dev/null
}
fires() { printf '%s' "$1" | jq -e '.decision == "block" or (.systemMessage // "" | test("structural-claim"))' >/dev/null 2>&1; }
ids="lagsc001 lagsc002 lagsc003"
cleanup() { for s in $ids; do rm -f /tmp/claude-structural-claim-$s; done; rm -f /tmp/claude-heedkey-structural-claim-evid*; }
cleanup

out=$(run lagsc001 "$BAD_REPLY" "$CLEAN_REPLY")
fires "$out" && ok "current reply makes an ungrounded authority claim, clean tail: fires" || bad "current bad, clean tail: fires ($out)"

out=$(run lagsc002 "$CLEAN_REPLY" "$BAD_REPLY")
[ -z "$out" ] && ok "current reply clean, claiming tail: silent" || bad "current clean, bad tail: silent ($out)"

tp="$T/lagsc003.jsonl"
{ jq -nc '{type:"user", message:{role:"user", content:"x"}}'
  jq -nc --arg t "$BAD_REPLY" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'; } > "$tp"
out=$(jq -nc --arg tp "$tp" --arg cwd "$T" '{session_id:"lagsc003", transcript_path:$tp, cwd:$cwd}' | bash "$HOOK" 2>/dev/null)
fires "$out" && ok "no last_assistant_message: falls back to the transcript" || bad "fallback to transcript ($out)"

# ── deploy shape. DEPLOY_MSG is the 21 Oct slack-automation reply, trimmed to its
# claim sentence plus the unrelated backtick path that used to clear any claim.
DEPLOY_MSG=$'All three things you asked for are built and pass every test suite. None of it is live: it\'s committed locally on main, not pushed and not deployed, because of your "NO MORE ACTIONS RUN IN YOUR REPO UNTIL NOV 1".\n\n> - I added `FOLD_MAX` with `os.getenv`, the same way the settings in `pr-board/app.py` are read.\n\nStill open: the deploy after Nov 1.'
DEPLOY_CLEAN="I'll deploy the service once you have reviewed the diff. The deploy script takes about two minutes."

run_read() { # run_read <sid> <reply> <file the turn reads>
  local tp="$T/$1.jsonl"
  { jq -nc '{type:"user", message:{role:"user", content:"can we ship?"}}'
    jq -nc --arg p "$3" '{type:"assistant", message:{content:[{type:"tool_use", name:"Read", input:{file_path:$p}}]}}'
    jq -nc --arg t "$2" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'; } > "$tp"
  jq -nc --arg s "$1" --arg m "$2" --arg tp "$tp" --arg cwd "$T" \
    '{session_id:$s, transcript_path:$tp, cwd:$cwd, last_assistant_message:$m}' | bash "$HOOK" 2>/dev/null
}
ids="$ids depsc001 depsc002 depsc003 depsc004 depsc005"
cleanup

out=$(run depsc001 "$DEPLOY_MSG" "$CLEAN_REPLY")
fires "$out" && ok "deploy: 'not live ... because of the Actions ban' with no deploy read: fires" || bad "deploy claim, no read: fires ($out)"

out=$(run_read depsc002 "$DEPLOY_MSG" "/repo/deploy/cloudrun/cloudbuild.yaml")
[ -z "$out" ] && ok "deploy: same message after reading the deploy workflow: silent" || bad "deploy claim after deploy read: silent ($out)"

out=$(run_read depsc003 "$DEPLOY_MSG" "/repo/pr-board/app.py")
fires "$out" && ok "deploy: reading an unrelated code file does not ground it: fires" || bad "deploy claim, unrelated read: fires ($out)"

out=$(run depsc004 "$DEPLOY_CLEAN" "$CLEAN_REPLY")
[ -z "$out" ] && ok "deploy: ordinary sentence about deploying, not a limit: silent" || bad "plain deploy mention: silent ($out)"

out=$(run depsc005 "${DEPLOY_MSG}"$'\nThe workflow is at deploy/cloudrun/cloudbuild.yaml:12.' "$CLEAN_REPLY")
fires "$out" && ok "deploy: file:line cite with no read this turn: fires (a cite is not evidence)" || bad "deploy cite without read: fires ($out)"

out=$(run_read depsc006 "${DEPLOY_MSG}"$'\nThe workflow is at deploy/cloudrun/cloudbuild.yaml:12.' "/repo/deploy/cloudrun/cloudbuild.yaml")
[ -z "$out" ] && ok "deploy: file:line cite after reading that file: silent" || bad "deploy cite after read: silent ($out)"

# ── evidence checks. runt <sid> <reply> <tool spec>...
#   spec = Read=<file> | Grep=<pattern> | Bash=<command> | Mcp=<path read through an MCP file reader>, optional "=>result text" for what it returned.
runt() {
  local sid="$1" reply="$2"; shift 2
  local tp="$T/$sid.jsonl" i=0 spec name rest res inp
  { jq -nc --arg u "${USER_MSG:-how does it work?}" '{type:"user", message:{role:"user", content:$u}}'
    for spec in "$@"; do
      i=$((i+1)); name="${spec%%=*}"; rest="${spec#*=}"; res=""
      case "$rest" in *"=>"*) res="${rest#*=>}"; rest="${rest%%=>*}" ;; esac
      case "$name" in
        Read) inp=$(jq -nc --arg v "$rest" '{file_path:$v}') ;;
        Grep) inp=$(jq -nc --arg v "$rest" '{pattern:$v}') ;;
        Mcp)  inp=$(jq -nc --arg v "$rest" '{repo:"o/r", path:$v}'); name="mcp__org__read_file" ;;
        *)    inp=$(jq -nc --arg v "$rest" '{command:$v}') ;;
      esac
      jq -nc --arg id "tu$i" --arg n "$name" --argjson inp "$inp" '{type:"assistant", message:{content:[{type:"tool_use", id:$id, name:$n, input:$inp}]}}'
      jq -nc --arg id "tu$i" --arg r "$res" '{type:"user", message:{content:[{type:"tool_result", tool_use_id:$id, content:$r}]}}'
    done
    jq -nc --arg t "$reply" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'; } > "$tp"
  jq -nc --arg s "$sid" --arg m "$reply" --arg tp "$tp" --arg cwd "$T" \
    '{session_id:$s, transcript_path:$tp, cwd:$cwd, last_assistant_message:$m}' | bash "$HOOK" 2>/dev/null
}
holds() { printf '%s' "$1" | jq -e '.decision == "block"' >/dev/null 2>&1; }
ids="$ids evid0001 evid0002 evid0003 evid0004 evid0005 evid0006 evid0007 evid0008 evid0009 evid0010 evid0011 evid0012 evid0013 evid0014 evid0015 evid0016 evid0017 evid0018 evid0019 evid0020 evid0021 evid0022"
cleanup

CLAIM='The `session_cache` layer is the source of truth for login state.'

out=$(runt evid0001 "$CLAIM" "Read=/repo/src/session_cache.py")
[ -z "$out" ] && ok "evidence: claim naming session_cache, turn read session_cache.py: passes" || bad "claim with matching read: passes ($out)"

out=$(runt evid0002 "$CLAIM" "Read=/repo/src/billing.py")
holds "$out" && ok "evidence: claim naming session_cache, turn read only billing.py: holds" || bad "claim with unrelated read: holds ($out)"

out=$(runt evid0003 "$CLAIM")
if holds "$out" && printf '%s' "$out" | jq -r .reason | rg -q 'session_cache' && printf '%s' "$out" | jq -r .reason | rg -q 'source of truth'; then
  ok "evidence: hold message quotes the claim and names session_cache as the thing to open"
else bad "hold message names claim and subject ($out)"; fi

out=$(runt evid0004 "$CLAIM" "Grep=session_cache")
[ -z "$out" ] && ok "evidence: a Grep for the symbol passes" || bad "grep for symbol passes ($out)"

out=$(runt evid0005 "$CLAIM" "Bash=rg -n session_cache /repo/src")
[ -z "$out" ] && ok "evidence: a Bash rg of the symbol passes" || bad "bash rg of symbol passes ($out)"

out=$(runt evid0006 "$CLAIM" "Read=/repo/src/auth.py=>def load():\n    return session_cache.get(uid)")
[ -z "$out" ] && ok "evidence: symbol seen in the result of a Read of another file passes" || bad "symbol in read result passes ($out)"

CITE='The `src/auth/session.py` module is the authority on login state (src/auth/session.py:42).'
out=$(runt evid0007 "$CITE" "Bash=sed -n '30,60p' /home/u/proj/src/auth/session.py")
[ -z "$out" ] && ok "evidence: citing file:line of a file sed-read this turn passes" || bad "cite of read file passes ($out)"

out=$(runt evid0008 "$CITE" "Read=/home/u/proj/src/other.py")
holds "$out" && ok "evidence: citing file:line of a file NOT read this turn holds" || bad "cite of unread file holds ($out)"

out=$(runt evid0019 "$CITE" "Bash=cat auth/session.py")
[ -z "$out" ] && ok "evidence: citing src/auth/session.py after reading it by a partial path passes" || bad "cite read by partial path passes ($out)"

out=$(runt evid0021 'Kit `5df2e74` ships it, with one `decideReviewItem` write path that settles counts once per job.')
[ -z "$out" ] && ok "evidence: 'write path' (a noun) after a named thing is not a writes-claim" || bad "write path noun not a claim ($out)"

out=$(runt evid0022 "${DEPLOY_MSG}" "Mcp=.github/workflows/render-preview.yml")
[ -z "$out" ] && ok "evidence: a workflow file read through an MCP file reader grounds a deploy claim" || bad "mcp read grounds deploy claim ($out)"

out=$(runt evid0020 'The `pipeline/ingest/` directory owns the queue.' "Bash=ls /repo/ingest")
[ -z "$out" ] && ok "evidence: a directory claim passes when the directory was listed" || bad "directory listed passes ($out)"

out=$(runt evid0009 "I looked at the code and verified it. All checks pass. $CLAIM")
holds "$out" && ok "evidence: words like 'verified' and 'checks pass' do not clear a named claim" || bad "verify words do not clear ($out)"

out=$(runt evid0010 "The weather is fine and the fix is small. Nothing else to report.")
[ -z "$out" ] && ok "evidence: plain prose with no claim passes" || bad "plain prose passes ($out)"

out=$(runt evid0011 "The Python backend is the source of truth for token validity.")
[ -z "$out" ] && ok "evidence: a claim that names no file or symbol is not held" || bad "unnamed claim not held ($out)"

out=$(runt evid0012 $'Here is what the grader said:\n> The `session_cache` layer is the source of truth for login state.\nNothing to add.')
[ -z "$out" ] && ok "evidence: a claim inside a blockquote is not the agent's own claim" || bad "blockquote not held ($out)"

out=$(runt evid0013 "$CLAIM [UNVERIFIED]")
[ -z "$out" ] && ok "evidence: [UNVERIFIED] tag passes" || bad "unverified tag passes ($out)"

out=$(runt evid0014 'The `ingest_daemon.py` writes the queue manifest on boot.')
holds "$out" && ok "evidence: 'named thing writes ...' with no read holds" || bad "named writes, no read holds ($out)"

out=$(runt evid0015 'The `ingest_daemon.py` writes the queue manifest on boot.' "Read=/repo/workers/ingest_daemon.py")
[ -z "$out" ] && ok "evidence: 'named thing writes ...' after reading it passes" || bad "named writes after read passes ($out)"

out=$(STRUCTCLAIM_SHAPES=deploy runt evid0016 "$CLAIM")
[ -z "$out" ] && ok "policy: STRUCTCLAIM_SHAPES without the authority shape does not fire" || bad "shape policy honoured ($out)"

# loop-safe: the same claim is held once, then stepped aside from.
out=$(runt evid0017 "$CLAIM")
holds "$out" || bad "loop-safe setup: first hold"
out2=$(runt evid0017 "$CLAIM")
if ! holds "$out2"; then ok "loop-safe: the same claim is not held a second time"; else bad "second identical claim must not block ($out2)"; fi

# telemetry: the ledger row carries THIS hook's session id, and a read after the hold settles it as heeded.
sid_full="evid0018-aaaa-bbbb-cccc-dddddddddddd"
rm -f "$WARN_LOG_STORE" /tmp/claude-heedkey-structural-claim-evid0018-*
out=$(runt "$sid_full" "$CLAIM")
row=$(jq -c 'select(.kind=="warn")' "$WARN_LOG_STORE" 2>/dev/null | tail -n 1)
if [ "$(printf '%s' "$row" | jq -r .sid)" = "$sid_full" ] && [ "$(printf '%s' "$row" | jq -r .action)" = block ] && [ "$(printf '%s' "$row" | jq -r .target)" = session_cache ]; then
  ok "telemetry: block row carries the hook's own session id, action and target"
else bad "telemetry row sid/action/target ($row)"; fi
out=$(runt "$sid_full" "$CLAIM" "Read=/repo/src/session_cache.py")
heed=$(jq -c 'select(.kind=="heed")' "$WARN_LOG_STORE" 2>/dev/null | tail -n 1)
if [ "$(printf '%s' "$heed" | jq -r .heeded)" = true ] && [ "$(printf '%s' "$heed" | jq -r .sid)" = "$sid_full" ]; then
  ok "telemetry: reading the subject after the hold records heeded:true"
else bad "heed row after read ($heed)"; fi
rm -f /tmp/claude-heedkey-structural-claim-evid0018-*

# ── soft rails: unsourced-url (blocks, skippable) and unsourced-ci (nudge). The reply texts are
# the real ones from session 04f67879 (atone mist-20261009-104053-51, 20261008-145035-1b, 20261008-145050-66).
export SOFT_RAIL_STATE="$T/skips" SOFT_RAIL_LOG="$T/soft-rails.jsonl"
export SOFT_RAIL_SNOOZE="$T/snooze-stub.sh" SNZ_FLAG="$T/snoozed"
printf '#!/bin/bash\n[ -e "$SNZ_FLAG" ]\n' > "$T/snooze-stub.sh"
rail_cleanup() { rm -f /tmp/claude-unsourced-url-scurl* /tmp/claude-unsourced-ci-scurl*; }
rail_cleanup
URL1='1. Log in at https://dashboard.scraperapi.com and find the API key section.'
URL2='- **Run list (GitHub Actions):** https://github.com/versable-git/enhancement-product/actions/workflows/e2e.yml?query=workflow%3A%22E2E+Tests%22. If that filter link misbehaves, open the Actions tab and pick **E2E Tests** in the left sidebar.'
CI1='Phase 3 is green and its fixes are merged (#331 merged at 12:28 UTC, #330 earlier). There is no open PR against `release` yet.'
nudges() { printf '%s' "$1" | jq -e '(.decision // "") == "" and (.systemMessage // "" | test("unsourced CI status"))' >/dev/null 2>&1; }
log_actions() { jq -r --arg r "$1" 'select(.rail==$r) | .action' "$SOFT_RAIL_LOG" 2>/dev/null | tr '\n' ' '; }

out=$(runt scurl001 "$URL1")
if holds "$out" && printf '%s' "$out" | jq -r .reason | rg -q 'unsourced-url' && printf '%s' "$out" | jq -r .reason | rg -q -- '--skip'; then
  ok "unsourced-url: the ScraperAPI dashboard link from memory is held, naming the rule and the skip"
else bad "scraperapi link held with reason ($out)"; fi
out=$(runt scurl002 "$URL2")
if holds "$out" && printf '%s' "$out" | jq -r .reason | rg -q 'e2e.yml'; then ok "unsourced-url: the e2e.yml Actions link is held and named"
else bad "e2e.yml link held ($out)"; fi
out=$(runt scurl003 "$URL1" "Bash=rg -n scraperapi /repo=>docs at https://dashboard.scraperapi.com/keys")
[ -z "$out" ] && ok "unsourced-url: the same link passes when a tool result this turn holds it" || bad "sourced link passes ($out)"
out=$(USER_MSG='the key page is https://dashboard.scraperapi.com, use it' runt scurl004 "$URL1")
[ -z "$out" ] && ok "unsourced-url: a link the owner gave in their message passes" || bad "owner-given link passes ($out)"
out=$(runt scurl005 'Log in at https://dashboard.scraperapi.com/account/keys/new and find the section.' "Bash=curl -s https://dashboard.scraperapi.com=>ok")
holds "$out" && ok "unsourced-url: a longer, composed path is not covered by a shorter sourced one" || bad "composed path held ($out)"
for u in 'Docs live at https://docs.scraperapi.com/getting-started.' 'Open http://localhost:3000/dashboard to see it.' 'The PR is https://github.com/versable-git/enhancement-product/pull/331.'; do
  out=$(runt scurl006 "$u"); [ -z "$out" ] && ok "unsourced-url: ordinary link passes: ${u:0:50}" || bad "ordinary link passes: $u ($out)"
done
out=$(runt scurl007 "$URL1 [UNVERIFIED]")
[ -z "$out" ] && ok "unsourced-url: an [UNVERIFIED] tag passes, as for every claim" || bad "unverified tag passes ($out)"

# the skip: refused when thin, one link, one session, single use, logged
out=$(CLAUDE_CODE_SESSION_ID=scurl010 bash "$HOOK" --skip https://dashboard.scraperapi.com --reason "needed here")
after=$(runt scurl010 "$URL1")
if printf '%s' "$out" | rg -q 'refused' && holds "$after"; then ok "skip: a thin reason is refused and the link is still held"; else bad "thin reason must refuse and still hold ($out | $after)"; fi
rail_cleanup; : > "$SOFT_RAIL_LOG"
CLAUDE_CODE_SESSION_ID=scurl011 bash "$HOOK" --skip https://dashboard.scraperapi.com --reason "the owner pasted this exact login page link in the ticket" >/dev/null
out=$(runt scurl011 "$URL1")
[ -z "$out" ] && ok "skip: a minted skip with a reason lets the link through" || bad "skip passes ($out)"
out=$(runt scurl011 "$URL1")
holds "$out" && ok "skip: it covers one attempt only, the next is held again" || bad "skip single-use ($out)"
la=$(log_actions unsourced-url)
[ "$la" = "skip-minted skip-used block " ] && ok "skip: minted, used and the later block are all in the log" || bad "log actions ($la)"
if jq -e 'select(.action=="skip-used") | (.reason | test("owner pasted")) and .target == "https://dashboard.scraperapi.com" and .session == "scurl011"' "$SOFT_RAIL_LOG" >/dev/null 2>&1; then
  ok "skip: the used row carries the reason, target and session"; else bad "skip-used row"; fi
CLAUDE_CODE_SESSION_ID=someoneelse bash "$HOOK" --skip https://dashboard.scraperapi.com --reason "the owner pasted this exact login page link in the ticket" >/dev/null
out=$(runt scurl012 "$URL1"); holds "$out" && ok "skip: another session's skip does not pass" || bad "other session skip ($out)"
touch "$SNZ_FLAG"; out=$(runt scurl014 "$URL1"); rm -f "$SNZ_FLAG"
[ -z "$out" ] && ok "snooze: the owner's expiring off-switch passes the link, and logs it" || bad "snooze passes ($out)"

# a retry is not a decision: held again, and let go with a note only after three holds
rail_cleanup
o1=$(runt scurl015 "$URL1"); o2=$(runt scurl015 "$URL1"); runt scurl015 "$URL1" >/dev/null; o4=$(runt scurl015 "$URL1")
if holds "$o1" && holds "$o2" && ! holds "$o4" && printf '%s' "$o4" | jq -e '.systemMessage | test("Not holding it again")' >/dev/null 2>&1; then
  ok "retry: the same link is held again on a retry, and released with a note on the fourth"; else bad "retry behaviour ($o2 | $o4)"; fi

# a release lets one link go, not the whole message: a made-up link sent with it is still held
rail_cleanup
for n in 1 2 3; do runt scurl032 "$URL1" >/dev/null; done
out=$(runt scurl032 "$URL1 Also the run list is at https://console.cloud.google.com/run/detail/asia-east2/made-up-svc/logs.")
if holds "$out" && printf '%s' "$out" | jq -r .reason | rg -q 'made-up-svc'; then ok "retry: a released link does not free a new made-up link sent with it"; else bad "release must not bypass other links ($out)"; fi
rail_cleanup

# the query names the destination: a sourced ?project=staging link does not source the ?project=prod one
STG='https://console.cloud.google.com/run/detail/asia-east2/svc?project=staging'
out=$(runt scurl030 'The service page is https://console.cloud.google.com/run/detail/asia-east2/svc?project=prod now.' "Bash=gcloud run services describe svc=>See $STG")
if holds "$out" && printf '%s' "$out" | jq -r .reason | rg -q 'project=prod'; then ok "unsourced-url: a sourced link with project=staging does not source the project=prod one"; else bad "query must identify the link ($out)"; fi
out=$(runt scurl031 "The service page is $STG now." "Bash=gcloud run services describe svc=>See $STG")
[ -z "$out" ] && ok "unsourced-url: the same link with the same query passes" || bad "same query passes ($out)"
rail_cleanup

# unsourced-ci: said once, never a hold
out=$(runt scurl020 "$CI1"); nudges "$out" && ok "unsourced-ci: 'Phase 3 is green' with no CI call is nudged, not held" || bad "ci nudge ($out)"
out=$(runt scurl021 "$CI1" "Bash=gh pr checks 331 --repo o/r=>build pass")
[ -z "$out" ] && ok "unsourced-ci: the same sentence after gh pr checks is silent" || bad "ci after gh call ($out)"
for s in "I will merge it once CI is green." "All 1,111 ci-kit tests pass."; do
  out=$(runt scurl022 "$s"); [ -z "$out" ] && ok "unsourced-ci: not a status claim: $s" || bad "ci false fire: $s ($out)"
done
rail_cleanup

cleanup
echo "---- pass=$pass fail=$fail"
trash "$T" 2>/dev/null || true
[ $fail -eq 0 ]

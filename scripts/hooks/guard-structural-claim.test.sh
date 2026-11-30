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
  { jq -nc '{type:"user", message:{role:"user", content:"how does it work?"}}'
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

cleanup
echo "---- pass=$pass fail=$fail"
trash "$T" 2>/dev/null || true
[ $fail -eq 0 ]

#!/usr/bin/env bash
# Checks tell-all.sh against a stand-in claude-ipc, so no real message is sent.
set -uo pipefail
S="$(cd "$(dirname "$0")" && pwd)/tell-all.sh"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); pass=0; fail=0
ok() { pass=$((pass+1)); echo "  ok    $1"; }; ko() { fail=$((fail+1)); echo "  FAIL  $1"; }

cat > "$T/claude-ipc" <<'EOF'
#!/bin/bash
if [ "$1" = peers ]; then [ -z "${STUB_DOWN:-}" ] || exit 1; cat "$STUB_PEERS"; exit 0; fi
body=""; prev=""
for a in "$@"; do [ "$prev" != --body-file ] || body=$(cat "$a"); prev="$a"; done
[ -z "${STUB_REFUSE:-}" ] || [[ " $* " != *" $STUB_REFUSE "* ]] || exit 2
printf '%s | body=%s\n' "${*%% --body-file*}" "$body" >> "$STUB_LOG"
EOF
chmod +x "$T/claude-ipc"
export PATH="$T:$PATH" STUB_PEERS="$T/peers.json" STUB_LOG="$T/send.log" CLAUDE_CODE_SESSION_ID=aaaaaaaa-0000-0000-0000-000000000000
unset CODEX_THREAD_ID
mkdir -p "$T/proj/sub" "$T/proj-other"

peer() { jq -nc --arg s "$1" --arg st "$2" --arg c "$3" --args '{sessionId:$s,status:$st,cwd:$c,aliases:$ARGS.positional}' "${@:4}"; }
{
  peer "$CLAUDE_CODE_SESSION_ID" live "$T/proj" me
  peer svc:user live "$T/proj" user
  peer 01a29abe-092f-7d83-b9c2-4ef4b0376421 idle "$T/proj" cx-claude-01a29abe
  peer bbbbbbbb-0000-0000-0000-000000000000 offline "$T/proj" gone
  peer cccccccc-0000-0000-0000-000000000000 idle "$T/proj/sub" cccccccc-0000-0000-0000-000000000000 app-cccccccc app-work app
  peer dddddddd-0000-0000-0000-000000000000 live "$T/proj-other" other
  echo '{"sessionId":"eeeeeeee-0","status":"live"}'
  echo '{"status":"live","aliases":["nosid"]}'
  echo '"junk"'
  peer ffffffff-0000-0000-0000-000000000000 live "" nocwd
} | jq -s '{peers:.}' > "$STUB_PEERS"

out=$(bash "$S" --dry-run); rc=$?
names=$(printf '%s\n' "$out" | awk '/^  /{print $1}' | sort | tr '\n' ' ')
[ $rc = 0 ] && [ "$names" = "app nocwd other " ] && ok "each live session once, by its friendliest name" || ko "list: rc=$rc names=$names"
[ ! -s "$STUB_LOG" ] && ok "dry run sends nothing" || ko "dry run sent"

out=$(bash "$S" --project "$T/proj" --dry-run)
[[ "$out" == *"1 session will"* && "$out" == *" app "* ]] && ok "--project keeps that folder and below, not a sibling" || ko "project: $out"

: > "$STUB_LOG"; msg='say "hi" `now` $(x)'
out=$(bash "$S" "$msg"); rc=$?
[ $rc = 0 ] && [ "$(rg -c . "$STUB_LOG")" = 3 ] && [[ "$out" == *"will get it:"*"sent to 3 of 3"* ]] && ok "lists first, then sends one each" || ko "send: rc=$rc $out"
rg -qF "body=$msg" "$STUB_LOG" && ok "text arrives byte for byte" || ko "body"
! rg -q -- '--wake|--for-owner' "$STUB_LOG" && [ "$(rg -c -- '--kind inform --no-reply-expected' "$STUB_LOG")" = 3 ] && ok "informs only, never a wake" || ko "flags"
echo "--- stand-in send log"; sed 's/^/    /' "$STUB_LOG"

: > "$STUB_LOG"; bash "$S" --owner >/dev/null
[ "$(rg -c -- '--for-owner' "$STUB_LOG")" = 3 ] && ok "--owner attaches the owner's turn" || ko "owner"
: > "$STUB_LOG"; out=$(STUB_REFUSE=--for-owner bash "$S" --owner 2>&1); rc=$?
[ $rc = 1 ] && [ ! -s "$STUB_LOG" ] && [ "$(printf '%s\n' "$out" | rg -c 'not sent to')" = 1 ] && ok "a refused --owner stops at once" || ko "owner refused: rc=$rc $out"
: > "$STUB_LOG"; out=$(STUB_REFUSE=other bash "$S" x 2>&1); rc=$?
[ $rc = 1 ] && [[ "$out" == *"not sent to other"*"sent to 2 of 3"* ]] && ok "one failed send is named and the rest go" || ko "partial: rc=$rc $out"

for args in "" "   " "--owner|text" "a|b" "--nope" "--project" "--project|$T/missing|x"; do
  IFS='|' read -r -a a <<< "$args"
  : > "$STUB_LOG"; bash "$S" ${a[@]+"${a[@]}"} >/dev/null 2>&1; rc=$?
  [ $rc = 2 ] && [ ! -s "$STUB_LOG" ] && ok "refused as typed wrong: '$args'" || ko "usage '$args' rc=$rc"
done
bash "$S" -h >/dev/null && ok "-h exits 0" || ko "help"

echo '{"peers":[]}' > "$STUB_PEERS"; out=$(bash "$S" x); rc=$?
[ $rc = 0 ] && [[ "$out" == *"nothing to send"* ]] && ok "empty list" || ko "empty: $rc $out"
echo '{}' > "$STUB_PEERS"; bash "$S" x >/dev/null 2>&1; [ $? = 1 ] && ok "missing peers field fails loudly" || ko "no field"
echo 'not json' > "$STUB_PEERS"; bash "$S" x >/dev/null 2>&1; [ $? = 1 ] && ok "unreadable list fails loudly" || ko "bad json"
STUB_DOWN=1 bash "$S" x >/dev/null 2>&1; [ $? = 1 ] && ok "broker down fails loudly" || ko "down"

command rm -rf "$T"
echo "---- pass=$pass fail=$fail"; [ $fail -eq 0 ]

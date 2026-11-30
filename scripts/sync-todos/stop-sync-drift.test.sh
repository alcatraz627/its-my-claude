#!/usr/bin/env bash
export HOOK_TEST=1  # keeps the hook's ledger row out of the live ledger
# Tests that the task-list drift check is advisory: a stale list prints a note
# and logs a soft row, and never blocks the turn.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; HOOK="$HERE/stop-sync.sh"
T=$(mktemp -d); REAL_HOME="$HOME"; export HOME="$T"
mkdir -p "$T/.claude/tasks" "$T/.claude/scripts/hooks" "$T/.claude/logs"
cp "$REAL_HOME/.claude/scripts/hooks/warn-log.sh" "$T/.claude/scripts/hooks/" 2>/dev/null
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok    $1"; }
bad() { fail=$((fail+1)); echo "  FAIL  $1"; }

# A transcript with three tasks created, then six edits.
TX="$T/tx.jsonl"; : > "$TX"
for i in 1 2 3; do
  jq -cn --arg i "$i" '{type:"assistant", message:{content:[{type:"tool_use", name:"TaskCreate", id:("c"+$i), input:{subject:("task "+$i), description:"d"}}]}}' >> "$TX"
  jq -cn --arg i "$i" '{type:"user", message:{content:[{type:"tool_result", tool_use_id:("c"+$i), content:("Task #"+$i+" created successfully: task "+$i)}]}}' >> "$TX"
done
for i in 1 2 3 4 5 6; do
  printf '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit","id":"e%s","input":{}}]}}\n' "$i" >> "$TX"
done
run() { jq -cn --arg tp "$TX" --arg a "${1:-false}" '{session_id:"sess-drift01", cwd:"/tmp", transcript_path:$tp, stop_hook_active:($a=="true")}' \
  | SYNC_DRIFT_TURNS=1 SYNC_DRIFT_EDITS=1 bash "$HOOK" 2>/dev/null; }

run >/dev/null            # first stop records the list
printf '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit","id":"e9","input":{}}]}}\n' >> "$TX"
out=$(run)
printf '%s' "$out" | rg -q 'task-list drift' && ok "a stale list prints the drift note" || bad "no drift note: $out"
printf '%s' "$out" | rg -q '"decision"' && bad "the drift check blocked: $out" || ok "the drift check never blocks"
printf '%s' "$out" | jq -e '.systemMessage' >/dev/null 2>&1 && ok "the note is a systemMessage" || bad "note is not a systemMessage: $out"

# MUTATION: the old block line, put back, must turn the 'never blocks' assertion red.
M="$T/mut.sh"; sed "s/'{systemMessage:\$m}'/'{decision:\"block\", reason:\$m}'/" "$HOOK" > "$M"; cp "$HERE"/_lib.sh "$HERE"/*.py "$HERE"/writeback.sh "$HERE"/summarize-store.sh "$T/" 2>/dev/null
rm -f "$T/.claude/tasks/.sync-sess-drift01.json"
jq -cn --arg tp "$TX" '{session_id:"sess-drift01", cwd:"/tmp", transcript_path:$tp}' | SYNC_DRIFT_TURNS=1 SYNC_DRIFT_EDITS=1 bash "$M" >/dev/null 2>&1
printf '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit","id":"e10","input":{}}]}}\n' >> "$TX"
out=$(jq -cn --arg tp "$TX" '{session_id:"sess-drift01", cwd:"/tmp", transcript_path:$tp}' | SYNC_DRIFT_TURNS=1 SYNC_DRIFT_EDITS=1 bash "$M" 2>/dev/null)
printf '%s' "$out" | rg -q '"decision":"block"' && ok "MUTATION: restoring the block makes it block (the assertion is load-bearing)" || bad "mutant did not block: $out"

echo "---- pass=$pass fail=$fail"
trash "$T" 2>/dev/null || true
[ $fail -eq 0 ]

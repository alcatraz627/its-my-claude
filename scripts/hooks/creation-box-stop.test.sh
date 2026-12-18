#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Tests for creation-box-stop.py on synthetic transcripts.
#   bash ~/.claude/scripts/hooks/creation-box-stop.test.sh
set -uo pipefail
H="${CREATION_BOX_HOOK:-$HOME/.claude/scripts/hooks/creation-box-stop.py}"
T=$(mktemp -d); export CREATION_BOX_STATE="$T"
pass=0; fail=0
ok(){ pass=$((pass+1)); echo "  ok    $1"; }; ko(){ fail=$((fail+1)); echo "  FAIL  $1"; }

# transcript <file> <command> <tool output> <final reply>
transcript() {
  python3 - "$@" <<'PY'
import json, sys
f, cmd, out, reply = sys.argv[1:5]
rows = [
  {"type": "user", "message": {"role": "user", "content": "do the thing"}},
  {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": cmd}}]}},
  {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": out}]}},
  {"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}},
]
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY
}
run() { printf '{"session_id":"%s","transcript_path":"%s"}' "$1" "$2" | python3 "$H"; }

ID="mist-20261026-101010-ab"
transcript "$T/a.jsonl" "bash ~/.claude/scripts/atone.sh add --slug x" "recorded $ID" "Logged it as $ID."
out=$(run s1 "$T/a.jsonl")
case "$out" in *'"decision": "block"'*) ok "an atone named in prose but not boxed blocks" ;; *) ko "no block: $out" ;; esac
case "$out" in *"$ID"*) ok "the block names the id" ;; *) ko "id missing: $out" ;; esac
out=$(run s1 "$T/a.jsonl")
case "$out" in *systemMessage*) ok "the same reply a second time is only a note" ;; *) ko "blocked twice: $out" ;; esac

transcript "$T/b.jsonl" "bash ~/.claude/scripts/atone.sh add --slug x" "recorded $ID" "$(printf '┌─ 🙏 atone · x ──\n│ %s · S2\n└──' "$ID")"
out=$(run s2 "$T/b.jsonl"); [ -z "$out" ] && ok "a boxed atone with its id passes" || ko "boxed reply blocked: $out"

transcript "$T/c.jsonl" "bash ~/.claude/scripts/propose.sh show prop-20261026-101010-cd" "prop-20261026-101010-cd ..." "It says this."
out=$(run s3 "$T/c.jsonl"); [ -z "$out" ] && ok "reading a proposal is not a creation" || ko "read blocked: $out"

P="prop-20261026-111111-ef"
transcript "$T/d.jsonl" "bash ~/.claude/scripts/propose.sh add --title t" "filed $P" "$(printf '┌─ 🏁 done · filed ──\n│ something else\n└──')"
out=$(run s4 "$T/d.jsonl")
case "$out" in *'"decision": "block"'*) ok "a box that leaves out the new id still blocks" ;; *) ko "no block: $out" ;; esac

transcript "$T/e.jsonl" "i-dream pin add --from-json -" "pinned pin-20261026101010-7e" "Pinned."
out=$(run s5 "$T/e.jsonl")
case "$out" in *pin-20261026101010-7e*) ok "a pin is a creation too" ;; *) ko "pin missed: $out" ;; esac

touch "$T/mute"; out=$(CREATION_BOX_GATE_OFF=1 run s6 "$T/a.jsonl"); [ -z "$out" ] && ok "the off switch silences it" || ko "off switch ignored"
[ -s "$T/creation-box-gate.jsonl" ] && ok "blocks are logged" || ko "no telemetry"

# Stale tail: the transcript's final reply is an older boxed message, the Stop input's
# last_assistant_message is the real reply, and the verdict follows the real one.
runm() { jq -nc --arg s "$1" --arg tp "$2" --arg m "$3" '{session_id:$s, transcript_path:$tp, last_assistant_message:$m}' | python3 "$H"; }
transcript "$T/s1.jsonl" "bash ~/.claude/scripts/atone.sh add --slug x" "recorded $ID" "$(printf '┌─ 🙏 atone · x ──\n│ %s · S2\n└──' "$ID")"
out=$(runm s7 "$T/s1.jsonl" "Logged it as $ID.")
case "$out" in *'"decision": "block"'*) ok "stale tail: the real reply without a box blocks" ;; *) ko "stale tail hid the real reply: $out" ;; esac
transcript "$T/s2.jsonl" "bash ~/.claude/scripts/atone.sh add --slug x" "recorded $ID" "Logged it as $ID."
out=$(runm s8 "$T/s2.jsonl" "$(printf '┌─ 🙏 atone · x ──\n│ %s · S2\n└──' "$ID")")
[ -z "$out" ] && ok "stale tail: an unboxed old row does not block a boxed real reply" || ko "judged the old transcript row: $out"

# The same turn ends again after a background notice: a record already shown is not asked for twice.
out=$(runm s8 "$T/s2.jsonl" "The build finished.")
[ -z "$out" ] && ok "a record shown at an earlier stop of the turn is not asked for again" || ko "asked twice: $out"
out=$(runm s9 "$T/s2.jsonl" "The build finished.")
case "$out" in *'"decision": "block"'*) ok "another session's showing does not count" ;; *) ko "no block: $out" ;; esac

# gcc-mods asks for the boxes first and draws them on screen; the gate then lets the turn end.
# A real proposal, so record-box.py has a record to draw.
RP="prop-20261216-074031-22"
transcript "$T/m.jsonl" "bash ~/.claude/scripts/propose.sh add --title t" "filed $RP" "Filed it."
shown=$(printf '{"session_id":"m1","transcript_path":"%s"}' "$T/m.jsonl" | python3 "$H" --show)
case "$shown" in *'"id": "'$RP'"'*'┌'*) ok "--show draws the owed box from the record" ;; *) ko "--show drew nothing: $shown" ;; esac
# --show only hands the box over. The mod marks it shown with --mark once it is on screen,
# so a draw that fails leaves the box owed.
again=$(printf '{"session_id":"m1","transcript_path":"%s"}' "$T/m.jsonl" | python3 "$H" --show)
[ "$again" = "$shown" ] && ok "--show hands over the same box again until --mark runs" || ko "--show marked it on its own: $again"
out=$(run m1 "$T/m.jsonl")
case "$out" in *'"decision": "block"'*) ok "a box handed over but not marked is still asked of the agent" ;; *) ko "no block before --mark: $out" ;; esac
python3 "$H" --mark m1 "$RP"
out=$(run m1 "$T/m.jsonl"); [ -z "$out" ] && ok "a box the mod marked shown is not asked of the agent" || ko "blocked after --mark: $out"
again=$(printf '{"session_id":"m1","transcript_path":"%s"}' "$T/m.jsonl" | python3 "$H" --show)
[ "$again" = '{"boxes": []}' ] && ok "--show does not hand over a marked box" || ko "handed over twice: $again"
# --mark takes a full session id (the hook keys on its first 8 characters), and odd input does nothing.
python3 "$H" --mark m6-long-session-id "$RP"; [ -e "$T/creation-box-m6-long--shown-$RP" ] && ok "--mark keys on the first 8 characters of the session id" || ko "no marker for a long session id"
n=$(ls "$T" | wc -l)
python3 "$H" --mark m7; python3 "$H" --mark m7 "../escape"; python3 "$H" --mark
[ "$(ls "$T" | wc -l)" = "$n" ] && ok "--mark with no ids, an unsafe id or no session writes nothing" || ko "--mark wrote on odd input"
out=$(run m2 "$T/m.jsonl")
case "$out" in *'"decision": "block"'*) ok "without the mod the gate still blocks" ;; *) ko "no fallback block: $out" ;; esac
# A record that cannot be drawn is not marked shown, so the agent is still asked for it.
shown=$(printf '{"session_id":"m3","transcript_path":"%s"}' "$T/a.jsonl" | python3 "$H" --show)
[ "$shown" = '{"boxes": []}' ] && ok "--show leaves out a record it cannot draw" || ko "drew a missing record: $shown"
out=$(run m3 "$T/a.jsonl")
case "$out" in *'"decision": "block"'*) ok "a record the mod could not draw still blocks" ;; *) ko "no block: $out" ;; esac

# The owner's mute silences the mod's boxes too: --show draws nothing, and marks nothing, while muted.
showm() { printf '{"session_id":"%s","transcript_path":"%s"}' "$1" "$T/m.jsonl" | python3 "$H" --show; }
shown=$(CREATION_BOX_GATE_OFF=1 showm m4)
[ "$shown" = '{"boxes": []}' ] && ok "--show draws nothing under the env switch" || ko "drew while switched off: $shown"
: > "$T/mutefile"
shown=$(CREATION_BOX_MUTE="$T/mutefile" showm m5)
[ "$shown" = '{"boxes": []}' ] && ok "--show draws nothing under the mute file" || ko "drew while muted: $shown"
shown=$(CREATION_BOX_MUTE="$T/no-such-file" showm m4)
case "$shown" in *'"id": "'$RP'"'*) ok "unmuted, the same input draws the box (the mute left no marker)" ;; *) ko "muted run lost the box: $shown" ;; esac

trash "$T" >/dev/null 2>&1
echo "---- pass=$pass fail=$fail"; [ $fail -eq 0 ]

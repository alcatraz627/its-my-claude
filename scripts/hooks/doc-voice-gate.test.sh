#!/bin/bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Checks the doc gate against real offending docs (must speak), their plain
# rewrites (must stay quiet), the scope rules, and the end-of-turn gate.
H="${GATE_UNDER_TEST:-$HOME/.claude/scripts/hooks/doc-voice-gate.py}"
FIX="$HOME/.claude/assets/reports/20261019-reader-doc-fixture"
WALL="$HOME/.claude/assets/reports/20261022-doc-gate-fixture"
# Recovered from the sessions that wrote them: the 19 Oct capabilities doc as first
# written, the 20 Oct PR status doc before and after its rewrite, and PR 60's two bodies.
REC="$HOME/.claude/assets/reports/20261027-readability-gate-fixture"
T=$(mktemp -d)
export DOC_VOICE_SNAP="$T/snap" DOC_VOICE_STATE="$T/state" DOC_VOICE_EXEMPT="$T/exempt.txt" DOC_VOICE_OFF=0
mkdir -p "$DOC_VOICE_STATE"
fail=0
run() { printf '{"session_id":"%s","tool_name":"Write","tool_input":{"file_path":"%s"}}' "${2:-s1}" "$1" | python3 "$H"; }
stop() { jq -cn --arg s "$1" --arg m "$2" '{session_id:$s, last_assistant_message:$m}' | python3 "$H" stop; }
expect() {
  local name="$1" want="$2" got="$3"
  if [ "$want" = silent ]; then
    [ -z "$got" ] && echo "ok   $name" || { echo "FAIL $name: ${got:0:200}"; fail=1; }
  else
    printf '%s' "$got" | grep -q -- "$want" && echo "ok   $name" || { echo "FAIL $name: '${got:0:200}'"; fail=1; }
  fi
}
mkdir -p "$T/docs/plan" "$T/notes" "$T/proj/.claude/docs"
cp "$FIX/cprd-parity-before.md" "$T/docs/plan/before.md"
cp "$FIX/cprd-parity-after.md" "$T/docs/plan/after.md"
expect "the ledger-style doc is flagged" "internal ledger" "$(run "$T/docs/plan/before.md")"
expect "and asks for a reader line" "reader:" "$(run "$T/docs/plan/before.md" s1r)"
expect "the plain rewrite is quiet" silent "$(run "$T/docs/plan/after.md")"
cp "$FIX/cprd-parity-before.md" "$T/notes/before.md"
expect "outside docs/ with no reader is out of scope" silent "$(run "$T/notes/before.md")"
{ printf -- '---\nreader: CEO\n---\n'; cat "$FIX/cprd-parity-before.md"; } > "$T/notes/declared.md"
expect "a declared human reader brings it into scope" "internal ledger" "$(run "$T/notes/declared.md")"
{ printf -- '---\nreader: agent\n---\n'; cat "$FIX/cprd-parity-before.md"; } > "$T/notes/agent.md"
expect "reader: agent outside docs/ is skipped" silent "$(run "$T/notes/agent.md")"
{ printf -- '---\nreader: agent\n---\n'; cat "$FIX/cprd-parity-before.md"; } > "$T/docs/plan/agent.md"
expect "reader: agent does not exempt a doc under docs/" "internal ledger" "$(run "$T/docs/plan/agent.md")"
echo "$T/docs/plan/agent.md" > "$DOC_VOICE_EXEMPT"
expect "the owner's exempt list does" silent "$(run "$T/docs/plan/agent.md")"
: > "$DOC_VOICE_EXEMPT"
cp "$FIX/cprd-parity-before.md" "$T/proj/.claude/docs/x.md"
expect "agent folders are skipped" silent "$(run "$T/proj/.claude/docs/x.md")"
{ cat "$FIX/cprd-parity-after.md"; printf '\n## Sources\n'; grep -v '^#' "$FIX/cprd-parity-before.md" | head -12; } > "$T/docs/plan/tail.md"
expect "ids inside a final Sources section do not count" silent "$(run "$T/docs/plan/tail.md")"
{ printf 'Plain intro.\n\n## Sources\n'; grep -v '^#' "$FIX/cprd-parity-before.md"; } > "$T/docs/plan/tail-dump.md"
expect "but a page moved wholesale into Sources is called out" "outweighs the page" "$(run "$T/docs/plan/tail-dump.md")"

# The wall of text: DIRECTIONS.md as the owner called it a wall, and as rewritten.
cp "$WALL/directions-wall.md" "$T/docs/plan/DIRECTIONS.md"
expect "the wall version is called a wall of text" "wall of text" "$(run "$T/docs/plan/DIRECTIONS.md" s9)"
cp "$WALL/directions-plain.md" "$T/docs/plan/plain-directions.md"
expect "its rewrite is quiet" silent "$(run "$T/docs/plan/plain-directions.md" s8)"

# The end of the turn: the doc as it stands decides, not the note.
expect "the turn may not end while the doc fails" '"decision": "block"' "$(stop s9 'Updated the directions file.')"
got=$(stop s9 'Still working on it.')
expect "nor a second time" '"decision": "block"' "$got"
expect "the block names the fresh-reader step (owner ruling D11)" 'fresh reader that did not write it' "$got"
got=$(stop s9 'Leaving it.')
expect "the third stop goes through and tells the owner" '"systemMessage"' "$got"
expect "naming the doc" "DIRECTIONS.md still fails" "$got"
expect "after that the session starts clean" silent "$(stop s9 'next turn')"

cp "$WALL/directions-wall.md" "$T/docs/plan/DIRECTIONS.md"
run "$T/docs/plan/DIRECTIONS.md" s7 >/dev/null
stop s7 'first try' >/dev/null
stop s7 'second try' >/dev/null
expect "calling the failing doc better is blocked once more" "tells the owner the doc is better" \
  "$(stop s7 'I rewrote DIRECTIONS so it reads better.')"
cp "$WALL/directions-wall.md" "$T/docs/plan/DIRECTIONS.md"
run "$T/docs/plan/DIRECTIONS.md" s6 >/dev/null
stop s6 'first' >/dev/null
stop s6 'second' >/dev/null
expect "an honest admission ends the turn, and the owner is told" '"systemMessage"' \
  "$(stop s6 'DIRECTIONS still fails the doc check: the tables are meant to be dense for agents.')"

run "$T/docs/plan/DIRECTIONS.md" s5 >/dev/null
cp "$WALL/directions-plain.md" "$T/docs/plan/DIRECTIONS.md"
expect "a doc fixed before the turn ends lets it end quietly" silent "$(stop s5 'Rewrote DIRECTIONS, now plain.')"
expect "a session that wrote no doc is never stopped" silent "$(stop s4 'done')"

# A doc that already failed before the turn: a small edit is not held, making it worse is.
R="$T/repo"; mkdir -p "$R/docs"
git -C "$R" init -q
cp "$WALL/directions-wall.md" "$R/docs/legacy.md"
git -C "$R" add docs/legacy.md
git -C "$R" -c user.email=t@t -c user.name=t commit -q -m legacy
printf '\nOne more short line.\n' >> "$R/docs/legacy.md"
expect "a legacy failing doc still gets the note" "already failed before this turn" "$(run "$R/docs/legacy.md" s3)"
expect "a small edit to it does not hold the turn" silent "$(stop s3 'Added a line to legacy.')"
printf '\n| a | %s |\n' "$(printf 'x%.0s' $(seq 1 200))" >> "$R/docs/legacy.md"
run "$R/docs/legacy.md" s2 >/dev/null
expect "making it worse does" '"decision": "block"' "$(stop s2 'Added a row.')"
git -C "$R" checkout -q -- docs/legacy.md
printf '\nOne more short line.\n' >> "$R/docs/legacy.md"
run "$R/docs/legacy.md" s1b >/dev/null
expect "calling it better while it fails does too" "tells the owner the doc is better" "$(stop s1b 'Made legacy.md much clearer.')"
cp "$WALL/directions-plain.md" "$R/docs/good.md"
git -C "$R" add docs/good.md
git -C "$R" -c user.email=t@t -c user.name=t commit -q -m good
cp "$WALL/directions-wall.md" "$R/docs/good.md"
run "$R/docs/good.md" s0 >/dev/null
expect "a doc that passed before and fails now holds the turn" '"decision": "block"' "$(stop s0 'Updated good.')"

# The two docs of 19 and 20 Oct that reached the owner as internal ledgers.
# The first sat under docs/ and is judged on sight; it got through because the
# gate was committed hours after it was written. The second sat under
# .claude/output/ with no reader line, which the scope skipped entirely.
cp "$REC/cprd-parity-original.md" "$T/docs/plan/original.md"
expect "the 19 Oct capabilities doc is flagged as written" "internal ledger" "$(run "$T/docs/plan/original.md" r1)"
O="$T/proj/.claude/output/20261019-pr-replies"; mkdir -p "$O"
runa() { printf '{"session_id":"%s","agent_id":"ag1","tool_name":"Write","tool_input":{"file_path":"%s"}}' "${2:-s1}" "$1" | python3 "$H"; }
TILDE='~'
cp "$REC/review-before-rewrite.md" "$O/review.md"
expect "the 20 Oct status doc is quiet while it is only a file" silent "$(run "$O/review.md" r2)"
run "$O/review.md" r2a >/dev/null
expect "but the turn may not end once the reply hands it over" '"decision": "block"' \
  "$(stop r2a "Status is in $O/review.md, merge order at the top.")"
run "$O/review.md" r2b >/dev/null
expect "and says it reads like an internal ledger" "internal ledger" "$(stop r2b "Status is in $O/review.md.")"
run "$O/review.md" r2c >/dev/null
expect "and offers the reader line as the way out" "reader: agent" "$(stop r2c "Status is in $O/review.md.")"
run "$O/review.md" r3 >/dev/null
expect "a reply that does not name the file never stops on it" silent "$(stop r3 'Status doc updated, check the PR board.')"
run "$O/review.md" r4 >/dev/null
expect "naming it with ~ works too" '"decision": "block"' "$(stop r4 "See ${O/#$HOME/$TILDE}/review.md")"
{ printf -- '---\nreader: agent\n---\n'; cat "$REC/review-before-rewrite.md"; } > "$O/agent.md"
run "$O/agent.md" r5 >/dev/null
expect "reader: agent clears a handed-over file" silent "$(stop r5 "Notes in $O/agent.md")"
cp "$REC/review-before-rewrite.md" "$O/seat.md"
runa "$O/seat.md" r6 >/dev/null
expect "a sub-agent's file is never held on the parent's reply" silent "$(stop r6 "Seat output at $O/seat.md")"
cp "$REC/review-after-rewrite.md" "$O/plain.md"
run "$O/plain.md" r7 >/dev/null
expect "the plain rewrite of the status doc passes when handed over" silent "$(stop r7 "Status is in $O/plain.md")"
{ printf -- '---\nreader: owner\n---\n'; cat "$REC/review-before-rewrite.md"; } > "$O/declared.md"
expect "a declared human reader brings a .claude file into scope" "internal ledger" "$(run "$O/declared.md" r8)"

# Update stamps are ledger marks of their own kind.
printf 'See the table.\n\nUpdated 2026-10-20 ~20:15 IST, mergeable.\n\nStatus at ~22:10: steps 1 to 8 merged (ab5722e).\n\nUpdated 20:15 by me, see `a/b.py:12` and `c/d.py:40`, 943e257 and 148f833, CAP-1, CAP-2, V1, V2.\n' > "$T/docs/plan/stamps.md"
expect "dated update lines count toward the ledger check" "internal ledger" "$(run "$T/docs/plan/stamps.md" r9)"

# Hard to skim: dense paragraphs, semicolon-spliced lines, internals-only runs.
P1='The cache keeps recent reads in memory for the length of one request. A second call with the same key gets the stored reply instead of going back to disk. Entries expire after sixty seconds so a stale value cannot linger for long. The size is capped at five hundred entries and the oldest one is dropped first.'
P2='The `fetch` in `src/lib/beehiiv.ts` memoizes the GET for 3s. Each retry adds an `X-Retry-Attempt` header, which changes the cache key. The `revalidate = 3600` setting then applies per key.'
S1='Phases run in order; within a phase the items are independent of each other, so any order inside one works.'
printf 'Intro.\n\n%s\n\n%s\n\n%s\n\nEnd.\n' "$P1" "$P1 More." "$P1 Again." > "$T/docs/plan/dense.md"
expect "dense paragraphs in a doc are called hard to skim" "hard to skim" "$(run "$T/docs/plan/dense.md" r10)"
printf '%s\n\n%s\n\n%s\n' "$S1" "$S1 Yes." "$S1 Always." > "$T/docs/plan/semis.md"
expect "semicolon-spliced long lines are called out" "glued with a semicolon or dash" "$(run "$T/docs/plan/semis.md" r11)"
printf '%s\n\n%s\n\n%s\n' "$P2" "$P2 One." "$P2 Two." > "$T/docs/plan/mech.md"
expect "runs of internals-only sentences are called out" "only name code" "$(run "$T/docs/plan/mech.md" r13)"
printf 'Intro.\n\n%s\n\n%s\n\n%s\n' "$P1" "$S1" "$P2" > "$T/docs/plan/few.md"
expect "one such block of each kind in a doc is allowed" silent "$(run "$T/docs/plan/few.md" r12)"

# Fixes from the 2026-10-29 gate diagnosis.
# A sub-agent's write gets the note in its own context but never holds the parent's turn.
cp "$WALL/directions-wall.md" "$T/docs/plan/seat.md"
got=$(printf '{"session_id":"q1","agent_id":"a-seat","tool_name":"Write","tool_input":{"file_path":"%s"}}' "$T/docs/plan/seat.md" | python3 "$H")
expect "a sub-agent's write still gets the note" "does not read as a doc" "$got"
expect "but the parent's turn is not held for it" silent "$(stop q1 'The seat is still working.')"
# A plain decline that names the doc ends the turn on the first stop, and the owner is told.
cp "$WALL/directions-wall.md" "$T/docs/plan/DIRECTIONS.md"
run "$T/docs/plan/DIRECTIONS.md" q2 >/dev/null
got=$(stop q2 'DIRECTIONS.md still fails the doc check, because a seat is rewriting it now.')
expect "an honest decline ends the turn at once" '"systemMessage"' "$got"
expect "and tells the owner it was left on purpose" "on purpose" "$got"
# Two docs admitted in one sentence both count.
cp "$WALL/directions-wall.md" "$T/docs/plan/one.md"; cp "$WALL/directions-wall.md" "$T/docs/plan/two.md"
run "$T/docs/plan/one.md" q3 >/dev/null; run "$T/docs/plan/two.md" q3 >/dev/null
expect "a plural admission covers both docs" '"systemMessage"' "$(stop q3 'one.md and two.md still fail the doc check.')"
# A claim word elsewhere in the reply, or a plain-word stem, does not count as calling the doc better.
cp "$WALL/directions-wall.md" "$T/docs/plan/testing.md"
run "$T/docs/plan/testing.md" q4 >/dev/null
expect "fixing a testing job is not a claim about testing.md" '"decision": "block"' \
  "$(stop q4 'Merged it. I also fixed the flaky testing job in CI.')"
stop q4 'Merged it.' >/dev/null
expect "and it is not treated as a claim, so the third stop lets go" '"systemMessage"' \
  "$(stop q4 'Merged it. I also fixed the flaky testing job in CI.')"
# Real names are not agent codes; separator rows are not long cells; indented fences are code.
printf 'Logs land in Amazon S3 as UTF-8 text. The P95 latency is 40 ms and P99 is 90 ms. EC2 hosts read them.\n\nCache is on redis.svc:6379 and the key used to sign is rotated. It is no longer cached.\n\nS3 and EC2 again, P95 and UTF-8, SHA-256 hashes, as of 2026-10-26.\n' > "$T/docs/plan/aws.md"
expect "common tech names and host:port are not ledger marks" silent "$(run "$T/docs/plan/aws.md" q5)"
SEP=$(printf -- '-%.0s' $(seq 1 170))
printf '| a | b |\n|%s|%s|\n| x | y |\n| x | y |\n|%s|%s|\n|%s|%s|\n' "$SEP" "$SEP" "$SEP" "$SEP" "$SEP" "$SEP" > "$T/docs/plan/sep.md"
expect "table separator rows are not long cells" silent "$(run "$T/docs/plan/sep.md" q6)"
printf '1. Run it:\n\n   ```bash\n   git show 943e257 a/b.py:12 c/d.py:40 943e258 943e259 e/f.py:9 g/h.py:3 1a2b3c4d\n   ```\n\nDone.\n' > "$T/docs/plan/fence.md"
expect "an indented fence is code, not prose" silent "$(run "$T/docs/plan/fence.md" q7)"
# Swapping dashes for semicolons is not an improvement: both count as glued lines.
D1='Phases run in order — within a phase the items are independent of each other, so any order inside one works.'
printf '%s\n\n%s\n\n%s\n' "$D1" "$D1 Yes." "$D1 Always." > "$T/docs/plan/dashes.md"
expect "dash-glued lines count like semicolon ones" "glued with a semicolon or dash" "$(run "$T/docs/plan/dashes.md" q8)"
# The note names the move, not just the count.
expect "the note points at the restructuring moves" "section 6b" "$(run "$T/docs/plan/dense.md" q9)"
# Shape: agent codes alone, long sentences, a long page with no sections.
{ printf 'Status for the owner.\n\n'; for i in 1 2 3 4; do printf 'S%d closed A%d and D%d holds per R%d, so the next step waits.\n\n' $i $i $i $i; done; } > "$T/docs/plan/codes.md"
expect "agent codes in running text are called out on their own" "agent codes" "$(run "$T/docs/plan/codes.md" q10)"
expect "and a new doc failing only on shape holds the turn" '"decision": "block"' "$(stop q10 'Wrote the status page.')"
printf '| id | what |\n|---|---|\n| A1 | x |\n| A2 | y |\n| A3 | z |\n| A4 | w |\n| A5 | v |\n| A6 | u |\n| A7 | t |\n| A8 | s |\n| A9 | r |\n| A10 | q |\n| A11 | p |\n' > "$T/docs/plan/idcol.md"
expect "codes in a table's id column are fine" silent "$(run "$T/docs/plan/idcol.md" q11)"
L='When a seller uploads a file the importer reads every column and maps it to a field and then checks the values against the catalog and then writes the rows it trusts and holds back the rest for review by a person.'
printf 'Intro.\n\n%s\n\n%s\n\n%s\n\n%s\n' "$L" "$L" "$L" "$L" > "$T/docs/plan/longs.md"
expect "a run of very long sentences is called out" "run past 40 words" "$(run "$T/docs/plan/longs.md" q12)"
{ printf 'Intro.\n\n'; for i in $(seq 1 90); do printf 'The sync job copies each row once a night. It skips rows that did not change. A failed row is retried the next night.\n\n'; done; } > "$T/docs/plan/flat.md"
expect "a long page with no sections is called out" "section headings" "$(run "$T/docs/plan/flat.md" q13)"

# Judged against the session's own pre-edit snapshot: only what got worse holds the turn.
# snap SID FILE [SOURCE]: the snapshot snapshot-pre-edit.sh would have written (empty = new file).
snap() {
  local d f key
  d=$(cd "$(dirname "$2")" && pwd -P); f="$d/$(basename "$2")"
  key=$(printf '%s' "$f" | shasum | awk '{print $1}')
  mkdir -p "$DOC_VOICE_SNAP/claude-presnap-${1:0:8}"
  if [ -n "${3:-}" ]; then cp "$3" "$DOC_VOICE_SNAP/claude-presnap-${1:0:8}/$key"; else : > "$DOC_VOICE_SNAP/claude-presnap-${1:0:8}/$key"; fi
}
mkdir -p "$T/docs/snap"
# An old failing doc, not in git, that the session only touched (a merge that removed markers).
cp "$WALL/directions-wall.md" "$T/docs/snap/old.md"
snap h1aaaaaa "$T/docs/snap/old.md" "$WALL/directions-wall.md"
printf '\nOne more short line.\n' >> "$T/docs/snap/old.md"
run "$T/docs/snap/old.md" h1aaaaaa >/dev/null
expect "a touched-only old doc passes at Stop" silent "$(stop h1aaaaaa 'Resolved the merge in old.md.')"
# The same edit with no snapshot and no git history has nothing to compare with, so it is judged whole.
cp "$WALL/directions-wall.md" "$T/docs/snap/nosnap.md"
run "$T/docs/snap/nosnap.md" h1bbbbbb >/dev/null
expect "with no snapshot and no commit the doc is judged whole" '"decision": "block"' "$(stop h1bbbbbb 'Touched nosnap.md.')"
# One new bad paragraph on top of the old doc is the agent's doing.
cp "$WALL/directions-wall.md" "$T/docs/snap/grown.md"
snap h1cccccc "$T/docs/snap/grown.md" "$WALL/directions-wall.md"
{ printf '\n'; for i in $(seq 1 60); do printf 'This sentence adds length to one paragraph without a break. '; done; printf '\n'; } >> "$T/docs/snap/grown.md"
run "$T/docs/snap/grown.md" h1cccccc >/dev/null
got=$(stop h1cccccc 'Added a section to grown.md.')
expect "a doc made worse still blocks" '"decision": "block"' "$got"
expect "and names the doc" "grown.md" "$got"
# A brand-new file has an empty snapshot and is judged whole.
{ printf -- '---\nreader: agent\n---\n'; cat "$FIX/cprd-parity-before.md"; } > "$T/docs/snap/ledger.md"
snap h1dddddd "$T/docs/snap/ledger.md"
run "$T/docs/snap/ledger.md" h1dddddd >/dev/null
expect "a new agent-written ledger doc blocks" '"decision": "block"' "$(stop h1dddddd 'Wrote ledger.md.')"
# Calling a failing doc better is blocked even when it did not get worse.
cp "$WALL/directions-wall.md" "$T/docs/snap/claimed.md"
snap h1eeeeee "$T/docs/snap/claimed.md" "$WALL/directions-wall.md"
printf '\nOne more short line.\n' >> "$T/docs/snap/claimed.md"
run "$T/docs/snap/claimed.md" h1eeeeee >/dev/null
expect "a reply calling a failing doc better still blocks" "tells the owner the doc is better" "$(stop h1eeeeee 'Made claimed.md much clearer.')"

# One note per change in the set of faults, not one per edit.
cp "$WALL/directions-wall.md" "$T/docs/snap/repeat.md"
expect "the first note is sent" "does not read as a doc" "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
expect "the same faults again are not repeated" silent "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
printf '\nOne more short line.\n' >> "$T/docs/snap/repeat.md"
expect "a small edit that leaves the same faults stays quiet" silent "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
printf '\n%s\n\n%s\n\n%s\n\n%s\n' "$L" "$L" "$L" "$L" >> "$T/docs/snap/repeat.md"
expect "a new kind of fault is noted" "run past 40 words" "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
printf '\nAnother short line.\n' >> "$T/docs/snap/repeat.md"
expect "and an edit that leaves the set alone is quiet again" silent "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
cp "$WALL/directions-plain.md" "$T/docs/snap/repeat.md"
run "$T/docs/snap/repeat.md" h2aaaaaa >/dev/null
cp "$WALL/directions-wall.md" "$T/docs/snap/repeat.md"
expect "a doc that was fixed and fails again is noted again" "does not read as a doc" "$(run "$T/docs/snap/repeat.md" h2aaaaaa)"
# --check FILE: judge one file on demand, wherever it lives and whatever mutes are set.
mkdir -p "$T/loose"
cp "$WALL/directions-wall.md" "$T/loose/wall.md"
cp "$WALL/directions-plain.md" "$T/loose/plain.md"
got=$(python3 "$H" --check "$T/loose/wall.md" 2>&1); code=$?
expect "--check names what is wrong with a file outside any doc folder" "wall of text" "$got"
expect "and leads with the file name" "wall.md does not read as a doc" "$got"
[ "$code" = 1 ] && echo "ok   and exits 1" || { echo "FAIL --check exit on a failing file: $code"; fail=1; }
expect "and does not nag for a reader line, since the check was asked for" silent "$(printf '%s' "$got" | grep 'reader:')"
got=$(python3 "$H" --check "$T/loose/plain.md" 2>&1); code=$?
expect "--check says a plain doc passes" "plain.md passes the doc check" "$got"
[ "$code" = 0 ] && echo "ok   and exits 0" || { echo "FAIL --check exit on a passing file: $code"; fail=1; }
got=$(DOC_VOICE_OFF=1 python3 "$H" --check "$T/loose/wall.md" 2>&1)
expect "--check still runs under the one-shot mute" "wall of text" "$got"
got=$(python3 "$H" --check "$T/loose/missing.md" 2>&1); code=$?
expect "--check on a missing file says so" "no such file" "$got"
[ "$code" = 2 ] && echo "ok   and exits 2" || { echo "FAIL --check exit on a missing file: $code"; fail=1; }
got=$(python3 "$H" --check 2>&1); code=$?
[ "$code" = 2 ] && echo "ok   --check with no path exits 2" || { echo "FAIL --check with no path: $code"; fail=1; }
before=$(ls "$DOC_VOICE_STATE" | wc -l | tr -d ' ')
python3 "$H" --check "$T/loose/wall.md" >/dev/null 2>&1
[ "$(ls "$DOC_VOICE_STATE" | wc -l | tr -d ' ')" = "$before" ] && echo "ok   --check leaves no session state behind" || { echo "FAIL --check wrote state"; fail=1; }

# A reasoned decline sticks for the session (2026-11-26 audit, F3). The replies below are the
# shapes seen in sessions db8d512f ("it's a live incident checklist") and 076c2049 ("a test fixture").
APPEND_CELL() { printf '\n| a | %s |\n' "$(printf 'x%.0s' $(seq 1 200))" >> "$1"; }
cp "$WALL/directions-wall.md" "$T/docs/plan/dec-one.md"
run "$T/docs/plan/dec-one.md" dc1 >/dev/null
got=$(stop dc1 'dec-one.md still fails the doc check, because it is a live checklist and the ids sit next to each step.')
expect "a reasoned decline ends the turn and the owner is told" "on purpose" "$got"
expect "and the same doc, edited again, is not noted again" silent "$(run "$T/docs/plan/dec-one.md" dc1)"
printf '\nOne more short line.\n' >> "$T/docs/plan/dec-one.md"
expect "a small edit to it stays quiet" silent "$(run "$T/docs/plan/dec-one.md" dc1)"
expect "and the next turn is not held for it" silent "$(stop dc1 'Added a line to dec-one.md.')"
cp "$WALL/directions-wall.md" "$T/docs/plan/dec-other.md"
expect "a doc that was never declined is still flagged" "does not read as a doc" "$(run "$T/docs/plan/dec-other.md" dc1)"
expect "the same doc in another session is still flagged" "does not read as a doc" "$(run "$T/docs/plan/dec-one.md" dc1x)"
APPEND_CELL "$T/docs/plan/dec-one.md"
expect "a declined doc that gets worse is flagged again" "does not read as a doc" "$(run "$T/docs/plan/dec-one.md" dc1)"
expect "and holds the turn again" '"decision": "block"' "$(stop dc1 'Added a row to dec-one.md.')"

# A decline with no reason ends the turn as before but is not remembered.
cp "$WALL/directions-wall.md" "$T/docs/plan/dec-bare.md"
run "$T/docs/plan/dec-bare.md" dc2 >/dev/null
expect "a bare decline still ends the turn" '"systemMessage"' "$(stop dc2 'dec-bare.md still fails the doc check.')"
expect "but the doc is flagged again on the next edit" "does not read as a doc" "$(run "$T/docs/plan/dec-bare.md" dc2)"

# "Leaving it as is" counts as a decline without the words "still fails".
cp "$WALL/directions-wall.md" "$T/docs/plan/dec-leave.md"
run "$T/docs/plan/dec-leave.md" dc3 >/dev/null
expect "leaving a doc as it is, with a reason, ends the turn" '"systemMessage"' \
  "$(stop dc3 "I'm leaving dec-leave.md as it is because it's a test fixture, not prose.")"
expect "and is remembered" silent "$(run "$T/docs/plan/dec-leave.md" dc3)"

# The end-of-turn check honours a remembered decline too (a doc handed over from .claude/output).
O2="$T/proj/.claude/output/20261126-decline"; mkdir -p "$O2"
cp "$REC/review-before-rewrite.md" "$O2/status.md"
run "$O2/status.md" dc4 >/dev/null
expect "a handed-over doc with a reasoned decline ends the turn" '"systemMessage"' \
  "$(stop dc4 "Status is in $O2/status.md, which still fails the doc check, because it is an internal status note.")"
run "$O2/status.md" dc4 >/dev/null
expect "handed over again, it is not held a second time" silent "$(stop dc4 "Status again in $O2/status.md")"
cp "$REC/review-before-rewrite.md" "$O2/status2.md"
run "$O2/status2.md" dc5 >/dev/null
stop dc5 "Status is in $O2/status2.md, which still fails the doc check." >/dev/null
run "$O2/status2.md" dc5 >/dev/null
expect "an unreasoned decline on a handed-over doc is held again" '"decision": "block"' "$(stop dc5 "Status again in $O2/status2.md")"

# Efficacy tuning (20261130-stop-gate-efficacy): a decline that names no file, outcome
# rows in the ledger, and agent ledgers judged only when handed over.
export WARN_LOG_STORE="$T/warn.jsonl"
cp "$WALL/directions-wall.md" "$T/docs/plan/un-one.md"
run "$T/docs/plan/un-one.md" un1 >/dev/null
expect "a decline that names no file ends the turn when one doc fails" "on purpose" \
  "$(stop un1 'The page still fails the doc check, because it is a live checklist.')"
expect "and, reasoned, it is remembered" silent "$(run "$T/docs/plan/un-one.md" un1)"
cp "$WALL/directions-wall.md" "$T/docs/plan/un-a.md"; cp "$WALL/directions-wall.md" "$T/docs/plan/un-b.md"
run "$T/docs/plan/un-a.md" un2 >/dev/null; run "$T/docs/plan/un-b.md" un2 >/dev/null
expect "with two docs failing, an unnamed singular decline does not cover them" '"decision": "block"' \
  "$(stop un2 'The page still fails the doc check, because it is a checklist.')"
expect "but 'both' does" "on purpose" "$(stop un2 'Both still fail the doc check, because they are checklists.')"
cp "$WALL/directions-wall.md" "$T/docs/plan/un-men.md"
run "$T/docs/plan/un-men.md" un3 >/dev/null
expect "a passing mention of the doc-voice check is not a decline" '"decision": "block"' \
  "$(stop un3 'I ran the doc voice check on everything.')"

cp "$WALL/directions-wall.md" "$T/docs/plan/heed.md"
run "$T/docs/plan/heed.md" hd1 >/dev/null
stop hd1 'Wrote it.' >/dev/null
printf '# Heed\n\nA short plain page for a person.\n' > "$T/docs/plan/heed.md"
run "$T/docs/plan/heed.md" hd1 >/dev/null
stop hd1 'Rewrote it.' >/dev/null
jq -e 'select(.kind=="heed" and .hook_id=="doc-voice-gate" and .sid=="hd1" and .heeded=="true")' "$WARN_LOG_STORE" >/dev/null 2>&1 \
  && echo "ok   a block followed by a fix writes a heeded:true row" || { echo "FAIL no heed row for hd1"; fail=1; }
jq -e 'select(.hook_id=="doc-voice-gate" and .sid=="un1" and .action=="soft" and .detail=="declined")' "$WARN_LOG_STORE" >/dev/null 2>&1 \
  && echo "ok   a decline is logged as a soft row, not dropped" || { echo "FAIL declined row missing"; fail=1; }

O3="$T/proj/.claude/output/20261130-ledger"; mkdir -p "$O3"
{ printf -- '---\nreader: owner\n---\n'; cat "$REC/review-before-rewrite.md"; } > "$O3/review-fixes.md"
expect "an agent ledger naming a reader is not judged on write" silent "$(run "$O3/review-fixes.md" lg1)"
expect "nor at the end of a turn that does not hand it over" silent "$(stop lg1 'Logged the fixes.')"
run "$O3/review-fixes.md" lg2 >/dev/null
expect "but it is judged once the reply hands it over" '"decision": "block"' "$(stop lg2 "Fixes are in $O3/review-fixes.md")"

# MUTATIONS: each new rule, removed alone, turns its assertion red. The mutants sit in a
# hooks/ folder beside a style/ link, because the gate loads its prose engine from ../style.
mkdir -p "$T/mut/hooks"; ln -s "$(dirname "$H")/../style" "$T/mut/style"
M="$T/mut/hooks/mut-unnamed.py"; sed 's/loose, loose_reason = unnamed_decline(reply, list(failing))/loose, loose_reason = False, False/' "$H" > "$M"
cp "$WALL/directions-wall.md" "$T/docs/plan/mu1.md"
printf '{"session_id":"mu1","tool_name":"Write","tool_input":{"file_path":"%s"}}' "$T/docs/plan/mu1.md" | PYTHONPATH="$(dirname "$H")" python3 "$M" >/dev/null
got=$(jq -cn '{session_id:"mu1", last_assistant_message:"The page still fails the doc check, because it is a live checklist."}' | PYTHONPATH="$(dirname "$H")" python3 "$M" stop)
printf '%s' "$got" | grep -q '"decision": "block"' && echo "ok   MUTATION: without the unnamed decline the same reply is blocked" || { echo "FAIL unnamed mutant: $got"; fail=1; }
M2="$T/mut/hooks/mut-ledger.py"; sed 's/if skippable(path) or agent_ledger(path):/if skippable(path):/' "$H" > "$M2"
got=$(printf '{"session_id":"mu2","tool_name":"Write","tool_input":{"file_path":"%s"}}' "$O3/review-fixes.md" | PYTHONPATH="$(dirname "$H")" python3 "$M2")
[ -n "$got" ] && echo "ok   MUTATION: without the ledger skip the reader-named ledger is judged on write" || { echo "FAIL ledger mutant silent"; fail=1; }

trash "$T" 2>/dev/null
exit $fail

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
mkdir -p "$T/repo/.git" "$T/repo/sub"
cp "$FIX/cprd-parity-before.md" "$T/repo/README.md"
expect "a repo's root README is judged with no reader line" "internal ledger" "$(run "$T/repo/README.md")"
{ printf -- '---\nreader: agent\n---\n'; cat "$FIX/cprd-parity-before.md"; } > "$T/repo/AGENTS.md"
expect "a repo's root AGENTS.md is judged even when it names an agent reader" "internal ledger" "$(run "$T/repo/AGENTS.md")"
cp "$FIX/cprd-parity-before.md" "$T/repo/sub/README.md"
expect "a README below the repo root stays out of scope" silent "$(run "$T/repo/sub/README.md")"
mkdir -p "$T/repo2/.git"
{ for b in 1 2 3 4; do printf '<p align="center">\n'; for i in 1 2 3 4 5 6; do printf '  <img alt="badge %s" src="https://img.shields.io/badge/some-long-badge-name-%s-blue?style=flat-square&logo=python&logoColor=white" />\n' "$i" "$i"; done; printf '</p>\n\n'; done; cat "$FIX/cprd-parity-after.md"; } > "$T/repo2/README.md"
expect "a badge block of raw HTML is markup, not a wall of text" silent "$(run "$T/repo2/README.md")"
{ cat "$FIX/cprd-parity-after.md"; printf '\n## Sources\n'; grep -v '^#' "$FIX/cprd-parity-before.md" | head -12; } > "$T/docs/plan/tail.md"
expect "ids inside a final Sources section do not count" silent "$(run "$T/docs/plan/tail.md")"
{ printf 'Plain intro.\n\n## Sources\n'; grep -v '^#' "$FIX/cprd-parity-before.md"; } > "$T/docs/plan/tail-dump.md"
expect "but a page moved wholesale into Sources is called out" "outweighs the page" "$(run "$T/docs/plan/tail-dump.md")"

# The wall of text: DIRECTIONS.md as the owner called it a wall, and as rewritten.
cp "$WALL/directions-wall.md" "$T/docs/plan/DIRECTIONS.md"
expect "the wall version is called a wall of text" "wall of text" "$(run "$T/docs/plan/DIRECTIONS.md" s9)"
# A paragraph that opens with an autolink or an inline tag is prose; a one-line comment hides only itself.
awk 'BEGIN{b=1} /^$/{b=1; print; next} {if(b) printf "<https://example.com/x> <kbd>K</kbd> "; b=0; print}' "$WALL/directions-wall.md" > "$T/docs/plan/autolink.md"
expect "a paragraph opening with an autolink or inline tag is still prose" "wall of text" "$(run "$T/docs/plan/autolink.md" s9a)"
awk 'BEGIN{b=1} /^$/{b=1; print; next} {if(b) print "<!-- note -->"; b=0; print}' "$WALL/directions-wall.md" > "$T/docs/plan/comment.md"
expect "a one-line comment above a paragraph does not hide the paragraph" "wall of text" "$(run "$T/docs/plan/comment.md" s9b)"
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
got=$(stop s2 'Added a row.')
expect "making it worse does" '"decision": "block"' "$got"
expect "and it names what rose, from what to what" "long table cells 13 to 14" "$got"
if printf '%s' "$got" | grep -q "Rewrite it until it passes"; then echo "FAIL a legacy doc is never asked for a full rewrite"; fail=1
else echo "ok   a legacy doc is never asked for a full rewrite"; fi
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
{ printf -- '---\nreader: CEO\n---\n'; printf '%s\n\n%s\n\n%s\n' "$P2" "$P2 One." "$P2 Two."; } > "$T/docs/plan/mech.md"
expect "runs of internals-only sentences are called out for a non-engineer reader" "only name code" "$(run "$T/docs/plan/mech.md" r13)"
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
# Version labels are names a reader knows, not agent codes (logger-crab's README, 2026-12-18).
{ printf 'Roadmap.\n\n'; for i in 1 2 3 4; do printf 'V1 ships first, V1.5 adds alerts, V2 adds search and V3 adds billing.\n\n'; done; } > "$T/docs/plan/versions.md"
expect "version labels like V1 and V1.5 are not agent codes" silent "$(run "$T/docs/plan/versions.md" q11v)"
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

# The sibling-doc rail (soft rail). The two openings are the real ones from the 15 Oct sor session
# (atone mist-20261015-154206-93): the conduit proposal written as a diff against the hub doc, and the
# standalone rewrite the owner accepted. Both are out of scope for the other checks (notes/, no reader line).
SB="$T/sor/notes"; mkdir -p "$SB"
printf '# Hub\n\nThe per-source model.\n' > "$SB/20261015-rithum-integration-hub.md"
printf '# Ingestion\n\nComplex ingestion.\n' > "$SB/20261006-rithum-and-complex-ingestion.md"
cat > "$SB/20261015-rithum-conduit.md" <<'EOF2'
# Rithum as the conduit

<!-- sessions: sor-c2d1c4ee@2026-10-15 -->

| | |
|---|---|
| For | Product and engineering |
| Serves | The alternative to per-source connectors: v6 integrates once, with Rithum, and reaches sources and channels through it |
| Read it and | You can say what v6 gets through Rithum alone, what still needs a direct connection, and what each customer must set up |
| Answers to | [20261015-rithum-integration-hub](20261015-rithum-integration-hub.md) (the per-source model; Rithum and PDM mechanics live there) |

On this page: 1. What changes · 2. Positions · 3. Shape · 4. Provenance through one store · 5. What still goes direct · 6. Onboarding a customer · 7. Temporary prices · 8. Risks · 9. To settle · 10. FAQ

## 1. What changes from the per-source model

| Area | Per-source model | Conduit model |
|---|---|---|
| Fitment | Direct | Direct (unchanged) |
EOF2
mkdir -p "$SB/plain"
cat > "$SB/plain/20261015-rithum-conduit.md" <<'EOF2'
# Rithum as the conduit

<!-- sessions: sor-c2d1c4ee@2026-10-15 -->

| | |
|---|---|
| For | Product and engineering |
| Serves | Deciding how v6 exchanges product data with sources and marketplaces through Rithum |
| Read it and | You can say what flows through Rithum, what goes direct, how each source keeps its identity, what a customer sets up, and how a temporary price works |
| Answers to | [02-concepts-and-flows](../02-concepts-and-flows.md), [03-architecture](../03-architecture.md), [20261006-rithum-and-complex-ingestion](20261006-rithum-and-complex-ingestion.md) |

On this page: 1. Positions · 2. Shape · 3. Rithum · 4. Provenance through one store · 5. PDM · 6. Who writes what · 7. Streams · 8. The consolidated record · 9. Temporary prices · 10. Onboarding a customer · 11. Customers not on Rithum · 12. What is doable · 13. Risks · 14. To settle · 15. FAQ · Evidence

## 1. Positions

Rithum is the only integration v6 builds for sources and channels.
EOF2
printf '# Ingestion\n\nComplex ingestion.\n' > "$SB/plain/20261006-rithum-and-complex-ingestion.md"
export SOFT_RAIL_STATE="$T/skips" SOFT_RAIL_LOG="$T/soft-rails.jsonl" SOFT_RAIL_SNOOZE="$T/snooze-stub.sh" SNZ_FLAG="$T/snoozed"
printf '#!/bin/bash\n[ -e "$SNZ_FLAG" ]\n' > "$T/snooze-stub.sh"
CONDUIT="$SB/20261015-rithum-conduit.md"
got=$(run "$CONDUIT" sb1)
expect "sibling: the conduit doc written as a diff against its hub is flagged on write" "set against another doc" "$got"
expect "sibling: the note names the neighbour and the diff word" "20261015-rithum-integration-hub.md, with .*What changes" "$got"
expect "sibling: the note names the way past" "doc-voice-gate.py --skip" "$got"
got=$(stop sb1 'Wrote the conduit proposal.')
expect "sibling: the turn is held at the end" '"decision": "block"' "$got"
expect "sibling: the hold repeats the reason and the rule" "set against another doc" "$got"
expect "sibling: the standalone rewrite is quiet on write" silent "$(run "$SB/plain/20261015-rithum-conduit.md" sb2)"
expect "sibling: and quiet at the end of the turn" silent "$(stop sb2 'Rewrote it as a standalone page.')"
printf '# Plan\n\nThe plan stays unchanged from last week, which nobody has written down.\n\nSee [the other plan](../elsewhere.md) for what changes.\n' > "$SB/lone.md"
expect "sibling: a diff word with no neighbour named is quiet" silent "$(run "$SB/lone.md" sb3)"
printf '# Plan\n\nThis page lists the pages: 20261015-rithum-integration-hub.md and 20261006-rithum-and-complex-ingestion.md.\n\nEach is separate.\n' > "$SB/lists.md"
expect "sibling: naming neighbours without a diff word is quiet" silent "$(run "$SB/lists.md" sb4)"
printf '# Plan\n\nThe first paragraph is plain.\n\nThe second paragraph is plain too.\n\nWhat changes from 20261015-rithum-integration-hub.md is listed below.\n' > "$SB/late.md"
expect "sibling: a comparison after the second block is not the opening" silent "$(run "$SB/late.md" sb4b)"
sed 's/^# Rithum as the conduit/# Docs index/' "$CONDUIT" > "$SB/README.md"
expect "sibling: an index page is exempt" silent "$(run "$SB/README.md" sb5)"
mkdir -p "$SB/.claude/output"; cp "$CONDUIT" "$SB/.claude/output/20261015-rithum-conduit.md"; cp "$SB/20261015-rithum-integration-hub.md" "$SB/.claude/output/"
expect "sibling: an agent working folder is not judged" silent "$(run "$SB/.claude/output/20261015-rithum-conduit.md" sb6)"
RS="$T/sibrepo"; mkdir -p "$RS/notes"; git -C "$RS" init -q
cp "$SB/20261015-rithum-integration-hub.md" "$RS/notes/"; cp "$CONDUIT" "$RS/notes/20261015-rithum-conduit.md"
git -C "$RS" add notes; git -C "$RS" -c user.email=t@t -c user.name=t commit -q -m old
printf '\nOne more line.\n' >> "$RS/notes/20261015-rithum-conduit.md"
expect "sibling: an existing doc that already read this way is not a new doc" silent "$(run "$RS/notes/20261015-rithum-conduit.md" sb7)"

# the skip: one reason, one doc, logged
SKIPPED="$SB/skipped-conduit.md"; cp "$CONDUIT" "$SKIPPED"
out=$(CLAUDE_CODE_SESSION_ID=sb8 python3 "$H" --skip "$SKIPPED" --reason "needed here")
expect "skip: a thin reason is refused" "refused" "$out"
expect "skip: and the doc is still flagged" "set against another doc" "$(run "$SKIPPED" sb8)"
CLAUDE_CODE_SESSION_ID=sb9 python3 "$H" --skip "$SKIPPED" --reason "the owner asked for a side by side of the two models here" >/dev/null
expect "skip: a reasoned skip lets the doc through on write" silent "$(run "$SKIPPED" sb9)"
expect "skip: and at the end of the turn" silent "$(stop sb9 'Wrote the side by side.')"
expect "skip: a later edit of the same doc in that session is not flagged again" silent "$(run "$SKIPPED" sb9)"
expect "skip: another session still sees the fault" "set against another doc" "$(run "$SKIPPED" sb10)"
OWNED="$SB/owned-conduit.md"; cp "$CONDUIT" "$OWNED"
CLAUDE_CODE_SESSION_ID=sbA python3 "$H" --skip "$OWNED" --reason "the owner asked for a side by side of the two models here" >/dev/null
expect "skip: another session meeting the doc does not use up the skip" "set against another doc" "$(run "$OWNED" sbB)"
expect "skip: so the session that minted it still gets through" silent "$(run "$OWNED" sbA)"
CLAUDE_CODE_SESSION_ID=elsewhere python3 "$H" --skip "$SB/lone2.md" --reason "the owner asked for a side by side of the two models here" >/dev/null
la=$(jq -r 'select(.rail=="sibling-doc") | .action' "$SOFT_RAIL_LOG" | sort | uniq -c | tr -s ' ' | tr '\n' ';')
case "$la" in *"block"*"skip-minted"*"skip-used"*) echo "ok   skip: block, minted and used rows are all in the log" ;; *) echo "FAIL skip log: $la"; fail=1 ;; esac
jq -e 'select(.action=="skip-used" and (.target | endswith("skipped-conduit.md"))) | (.reason | test("side by side")) and .session == "sb9" and (.target | endswith("skipped-conduit.md"))' "$SOFT_RAIL_LOG" >/dev/null 2>&1 \
  && echo "ok   skip: the used row carries the reason, session and file" || { echo "FAIL skip-used row"; fail=1; }
jq -e 'select(.action=="block" and (.target | endswith("20261015-rithum-conduit.md")))' "$SOFT_RAIL_LOG" >/dev/null 2>&1 \
  && echo "ok   the held turn is logged as a block row" || { echo "FAIL block row"; fail=1; }
touch "$SNZ_FLAG"; cp "$CONDUIT" "$SB/snoozed-conduit.md"
expect "snooze: the owner's expiring off-switch lets the doc through" silent "$(run "$SB/snoozed-conduit.md" sb11)"; rm -f "$SNZ_FLAG"
expect "snooze: once it expires, the same doc in the same session is judged again" "set against another doc" "$(run "$SB/snoozed-conduit.md" sb11)"

# --check carries the session context the sibling rail needs: a new doc set against its neighbour fails,
# one already committed does not, and the check consumes no skip token and writes no state.
got=$(python3 "$H" --check "$CONDUIT" 2>&1); code=$?
expect "sibling: --check names the comparison with a neighbour" "set against another doc" "$got"
[ "$code" = 1 ] && echo "ok   sibling: and --check exits 1" || { echo "FAIL sibling --check exit on a new conduit doc: $code"; fail=1; }
got=$(python3 "$H" --check "$RS/notes/20261015-rithum-conduit.md" 2>&1); code=$?
[ "$code" = 0 ] && echo "ok   sibling: --check passes a doc that was already committed" || { echo "FAIL sibling --check on a committed doc: $code"; fail=1; }
CLAUDE_CODE_SESSION_ID=sb12 python3 "$H" --skip "$SB/skip-then-check.md" --reason "the owner asked for a side by side of the two models here" >/dev/null
cp "$CONDUIT" "$SB/skip-then-check.md"
python3 "$H" --check "$SB/skip-then-check.md" >/dev/null 2>&1
expect "sibling: --check leaves a minted skip alone for the session that minted it" silent "$(run "$SB/skip-then-check.md" sb12)"

# Reader-aware checks: the reader line decides which pushes apply, a developer or agent doc that
# explains itself to a beginner fails (the image kit README of 2026-11-20, which the owner called
# coddling), and any doc that narrates its own draft history fails.
RD="$T/docs/reader"; mkdir -p "$RD"
cat > "$RD/coddle.md" <<'EOF2'
# Imagine Kit

Make images from a written prompt. It runs in your browser. Where the drawing happens depends on your computer, and the next section tells you which case is yours.

## Which computer can do what

Find your computer in this table first. It decides how you set up.

| Your computer | Can it draw by itself? | Speed for one image |
|---|---|---|
| Mac, M-series chip, 24 GB memory or more | Yes | 10 to 30 seconds |
| Linux or Windows, NVIDIA card with 12 to 19 GB | Yes, with a lighter copy of the model | 90 to 150 seconds |

Three things to know when reading it:

- The graphics card's own memory is what counts on Linux and Windows, not the computer's memory.
- "Cannot draw by itself" is not the end. The app still installs and works.

## If your computer cannot draw by itself

You have two ways to make images. Both use the same app.

At the top right of the app, pick **Gemini image** or **GPT image**. Your prompt and your source images are sent to that company to be drawn.

### Windows

The kit runs inside WSL, which is Windows' own way of running Linux. Everything below is typed there.

You then run the installer and open the address it prints in your normal browser.
EOF2
cat > "$RD/dense.md" <<'EOF2'
# Retry path

Requests go through `src/net/client.ts:41`, which wraps `fetchWithRetry` (`src/net/retry.ts:12`).

| Case | Where | Behaviour |
|---|---|---|
| 429 | `src/net/retry.ts:58` | wait `Retry-After`, max 3 tries |
| 5xx | `src/net/retry.ts:77` | exponential, 200 ms base, cap 5 s |
| abort | `src/net/client.ts:93` | no retry; surfaces `AbortError` |
| DNS | `src/net/dns.ts:20` | one retry, no backoff |

The backoff constant lives in `src/net/config.ts:7`. The jitter is `Math.random() * 0.25` in `src/net/retry.ts:81`. The cap is read from `RETRY_CAP_MS` in `src/net/config.ts:9`. Tests: `src/net/retry.test.ts:15`, `:44`, `:102`.

Introduced in 4f2a9c1, reworked in 91b7e3d. The 429 branch was added in c0de5a2 after the 12 Nov incident. Open: whether `DNS` should share the cap (a77b3e9 left it out).

- `RETRY_MAX=3` default, `0` disables.
- Idempotency keys: `src/net/idem.ts:30`, sent only on POST.
EOF2
cat > "$RD/history.md" <<'EOF2'
# Clanky next steps

Clanky answers in the thread it was asked in and files issues on request.

The earlier draft got the filing flow wrong: it posted a card before the issue existed. This version replaces the first draft and posts one reply with the link. The text was re-read at commit 4f2a9c1 and matches the code.

You called this too short, so the Rollout section is longer than it was. The tone rules were rewritten after the second review.

## Rollout

Ship behind `CLANKY_FILING=1` and turn it on per channel.
EOF2
cat > "$RD/current.md" <<'EOF2'
# Clanky next steps

Clanky answers in the thread it was asked in and files issues on request.

It posts one reply that carries the issue link. No card is posted before the issue exists. The behaviour matches `src/filing.ts`.

## Rollout

Ship behind `CLANKY_FILING=1` and turn it on per channel.

## Tone

One short reply per ask. Names are written as plain text, never as raw ids.
EOF2
got=$(run "$RD/coddle.md" rd1)
expect "reader: a developer doc that explains itself to a beginner is called out" "explaining to a beginner" "$got"
expect "reader: the note names the reader before it says what is wrong" 'reader developer.*explaining to a beginner' "$got"
expect "reader: the unnamed reader is said to be the default" "the default for repo docs" "$got"
expect "reader: the note says how to change the reader" 'reader: <who>' "$got"
got=$(python3 "$H" --check "$RD/coddle.md" 2>&1)
expect "reader: --check names the reader on its first line" "coddle.md does not read as a doc for a person (reader developer" "$got"
run "$RD/coddle.md" rd2 >/dev/null
got=$(stop rd2 'Wrote the setup guide.')
expect "reader: a new coddling doc holds the turn" '"decision": "block"' "$got"
expect "reader: and the hold names the reader first" 'coddle.md (reader developer.*explaining to a beginner' "$got"
{ printf -- '---\nreader: agent\n---\n'; cat "$RD/coddle.md"; printf "\nDon't worry about the setup. It's fine to start with the app.\n\nGood to know: nothing here is hard.\n"; } > "$RD/coddle-agent.md"
expect "reader: an agent reader gets the check under docs/, minus second-person narration" "explaining to a beginner" "$(run "$RD/coddle-agent.md" rd3)"
{ printf -- '---\nreader: CEO\n---\n'; cat "$RD/coddle.md"; } > "$RD/coddle-ceo.md"
expect "reader: a non-engineer reader keeps the plain prose" silent "$(run "$RD/coddle-ceo.md" rd4)"
printf '# Setup\n\nYou can run `make test` before you push. You will see `ok` for each of the 12 suites. You open `docs/setup.md` for the rest. Your token goes in `~/.config/x/token`. You then run `./install.sh --yes`. Your build lands in `dist/` after 40 s.\n\nYou get a report in `out/report.md`.\n' > "$RD/second-person-concrete.md"
expect "reader: second person with a command, number or path is not coddling" silent "$(run "$RD/second-person-concrete.md" rd5)"
printf '# Setup\n\nYou have two ways to make images. You pick one. You then wait. Your prompt is sent. Things to know:\n\nIt works.\n' > "$RD/few.md"
expect "reader: five such sentences in a short doc are over the line" "explaining to a beginner" "$(run "$RD/few.md" rd6)"
{ printf '# Setup\n\nYou have two ways to make images. You pick one. You then wait. Your prompt is sent.\n\n'; for i in $(seq 1 30); do printf 'The job copies row %d to the cache.\n\n' "$i"; done; } > "$RD/four.md"
expect "reader: four such sentences stay under the line" silent "$(run "$RD/four.md" rd6b)"
cp "$RD/dense.md" "$RD/dense-dev.md"
expect "reader: a dense doc with file:line, shas and fragments passes by default" silent "$(run "$RD/dense.md" rd7)"
{ printf -- '---\nreader: developer\n---\n'; cat "$RD/dense.md"; } > "$RD/dense-dev.md"
expect "reader: and passes for reader developer" silent "$(run "$RD/dense-dev.md" rd8)"
expect "reader: and the turn is not held for it" silent "$(stop rd8 'Wrote the retry doc.')"
{ printf -- '---\nreader: CEO\n---\n'; cat "$RD/dense.md"; } > "$RD/dense-ceo.md"
expect "reader: the same doc for a non-engineer reader is an internal ledger" "internal ledger" "$(run "$RD/dense-ceo.md" rd9)"
{ printf -- '---\nreader: developer\n---\n'; cat "$T/docs/plan/stamps.md"; } > "$RD/stamps-dev.md"
expect "reader: update stamps still make a developer doc a ledger" "internal ledger" "$(run "$RD/stamps-dev.md" rd10)"
{ printf -- '---\nreader: developer\n---\n'; printf '%s\n\n%s\n\n%s\n' "$P2" "$P2 One." "$P2 Two."; } > "$RD/mech-dev.md"
expect "reader: runs of code names are fine for a developer" silent "$(run "$RD/mech-dev.md" rd11)"
got=$(run "$RD/history.md" rd12)
expect "history: a doc that narrates its drafts is called out" "own draft history" "$got"
expect "history: the note names the reader" "reader developer" "$got"
expect "history: and says where history belongs" "commit or PR text" "$got"
{ printf -- '---\nreader: CEO\n---\n'; cat "$RD/history.md"; } > "$RD/history-ceo.md"
expect "history: it applies to a non-engineer reader too" "own draft history" "$(run "$RD/history-ceo.md" rd13)"
expect "history: the same page stated as the current state is quiet" silent "$(run "$RD/current.md" rd14)"
run "$RD/history.md" rd15 >/dev/null
expect "history: a new doc that narrates its drafts holds the turn" '"decision": "block"' "$(stop rd15 'Wrote the next steps doc.')"
printf '# Decisions\n\nThe owner asked for one reply per ask. The owner rejected the card. The user said no emails.\n\nThe scan has a first pass that lists files and a second pass that reads them. Write a first draft, then review it.\n' > "$RD/attribution.md"
expect "history: attribution and pass-by-pass procedure are not draft history" silent "$(run "$RD/attribution.md" rd16)"
printf '# Notes\n\nThis week the importer runs nightly. It ran twice last week.\n\nThe job copies rows.\n' > "$RD/weekly.md"
expect "history: one relative-time phrase is not enough" silent "$(run "$RD/weekly.md" rd17)"

# Reader parsing and detector precision, from the review of 18 Dec 2026: a negated reader is not a
# developer, blank and CRLF reader lines read as written, and ordinary developer prose is not draft
# history or coddling.
n=0
for who in "non-engineer" "Non-Technical owner" "not an engineer" "a friend, not a developer" "non-developer"; do
  n=$((n+1))
  { printf -- '---\nreader: %s\n---\n' "$who"; cat "$RD/coddle.md"; } > "$RD/nonreader-$n.md"
  expect "reader: '$who' keeps the plain prose a non-engineer reads" silent "$(run "$RD/nonreader-$n.md" rn$n)"
  { printf -- '---\nreader: %s\n---\n' "$who"; cat "$RD/dense.md"; } > "$RD/nonreader-dense-$n.md"
  expect "reader: and is judged like a non-engineer: the dense doc is a ledger" "internal ledger" "$(run "$RD/nonreader-dense-$n.md" rnd$n)"
done
{ printf -- '---\nreader:   \n---\n'; cat "$RD/coddle.md"; } > "$RD/space-reader.md"
expect "reader: a reader line holding only spaces names nobody" "the default for repo docs" "$(python3 "$H" --check "$RD/space-reader.md" 2>&1)"
got=$(PYTHONPATH="$(dirname "$H")" python3 -c '
import importlib.util, sys
sp = importlib.util.spec_from_file_location("g", sys.argv[1]); g = importlib.util.module_from_spec(sp); sp.loader.exec_module(g)
print(g.reader_of("---\r\nreader: CEO\r\n---\r\nbody"), g.reader_class("\ufeff---\nreader: non-engineer\n---\nbody"))' "$H")
expect "reader: a CRLF frontmatter or a byte-order mark does not hide the reader" "^ceo non-engineer$" "$got"
{ printf -- '---\nReader: CEO\n---\n'; cat "$RD/coddle.md"; } > "$RD/capital-reader.md"
expect "reader: a capitalised Reader: key is read" silent "$(run "$RD/capital-reader.md" rn21)"

cat > "$RD/dev-words.md" <<'EOF2'
# Client and scheduler notes

If you called the API before init() returned, the call threw NotReady (src/client.ts:44). If you called it from a worker, the worker needed its own init() too. When you asked the daemon to stop during a flush, the flush finished first.

The scheduler was rewritten to use epoll instead of a poll loop (src/sched/loop.rs:12). The queue was reworked from a linked list to a ring buffer because of lock contention. The retry table is now rewritten from YAML to TOML. As of commit 3f2a9c14 the timer wheel has 256 slots.

Behaviour that changed since the last release: the default port changed from 8080 to 8443, and tokens expire after 12 h, which changed since the earlier 4.2 behaviour. This spec supersedes the previous version and replaces the old plan for the flag rollout.

Status: draft. This draft proposes a bounded queue. This draft does not cover the dead-letter path. The third draft of the wire format is frozen; the second draft is not.

The scorer counts a case as failed when the model got wrong the unit or the sign, or got it wrong twice.
EOF2
expect "history: ordinary developer prose about rewrites, drafts and commits is quiet" silent "$(run "$RD/dev-words.md" rh0)"
printf '# Eval harness\n\nThe scorer compares the answer with the expected one. A case counts as failed when the model got wrong the unit or the sign.\n\n| Flag | Effect |\n|---|---|\n| `--cases N` | run the first N cases |\n| `--json` | print one JSON row per case |\n\nRun `python3 eval.py --cases 20 --json` for a quick pass. As of commit 4f2a9c1 the scorer also checks units.\n' > "$RD/eval-harness.md"
expect "history: a plain eval doc with a flag table is not draft history" silent "$(run "$RD/eval-harness.md" rh01)"
n=0
while IFS= read -r line; do
  n=$((n+1))
  printf '# Plan\n\n%s\n\nThe job copies rows to the cache.\n\n%s\n' "$line" "$line" > "$RD/narr-$n.md"
  expect "history: narration is called out ($line)" "own draft history" "$(run "$RD/narr-$n.md" rh$n)"
done <<'EOF2'
In the first draft, retries were unbounded.
Earlier versions of this doc said retries were unbounded.
Revised after feedback from the owner.
I rewrote this section after the review.
This section was updated after the review round.
The previous version of this plan used 5 waves.
Changes since the first draft: retries are bounded.
Rewritten after the review: retries are bounded.
v2 of this doc replaces v1.
EOF2
printf '# Audit\n\nThe table doc says "an earlier draft of this doc said" twice, and `an earlier draft` once. The note "an earlier draft of this doc counted" is quoted too.\n' > "$RD/quoted.md"
expect "history: a phrase inside quotes or code is cited, not said" silent "$(run "$RD/quoted.md" rh30)"

cat > "$RD/agent-guide.md" <<'EOF2'
---
reader: agent
---
# Reviewer seat guide

You own the review queue. You pick the next PR by age. You read the diff before the description.
You decide whether a finding blocks. Your report goes to the supervisor, not the author.
You write findings as the file and the input that breaks. You stop when the queue is empty.
Your output file is the only thing the supervisor reads.
EOF2
expect "reader: second-person directives to an agent are its register, not coddling" silent "$(run "$RD/agent-guide.md" rn30)"
cat > "$RD/we-plan.md" <<'EOF2'
# Cutover plan

We will move the auth service to the new cluster after the soak ends.
We're keeping the old path until the error rate settles.
We'll drop the legacy token format once clients upgrade.
We will freeze deploys during the cutover window.
We're also holding the DNS change until the last check passes.
Let's keep the rollback script ready the whole time.

| Step | Owner | Gate |
|---|---|---|
| Soak | infra | error rate under 0.1% |
| Cutover | infra | green checks |
EOF2
expect "reader: a team's plan voice ('We will', 'Let's keep') is not coddling" silent "$(run "$RD/we-plan.md" rn31)"
cat > "$RD/nav-lines.md" <<'EOF2'
# Flags

The following table lists the flags `--force`, `--dry`, `--json`.

| Flag | Effect |
|---|---|
| --force | overwrite |
| --dry | no writes |
| --json | machine output |

See the exit codes below.
See the defaults below.
Read the notes below before you upgrade.
The next section shows the exit codes for each flag.
The following table lists the defaults.
It's fine to omit `--dry` in CI; the job is read-only.
Heads up: `--force` skips the lock check.
Keep this in mind when scripting: `--json` changes the exit code on warnings.
Here's how the lock works: it is a pidfile at `/run/tool.pid`.
Good to know: the pidfile is removed on SIGTERM.
EOF2
expect "reader: navigation and notes that carry a flag or path are reference, not coddling" silent "$(run "$RD/nav-lines.md" rn32)"

# End to end on empty and odd input: nothing crashes, nothing is flagged by accident.
: > "$RD/empty.md"
printf -- '---\nreader: developer\n---\n' > "$RD/front-only.md"
printf '| a | b\n|--|\n| x |\n|\n' > "$RD/bad-table.md"
printf '# T\n\n| only | a | table |\n|---|---|---|\n| aaaaa | bbbbb | ccccc |\n' > "$RD/table-only.md"
printf '# T\n\nYou have it' > "$RD/no-newline.md"
{ printf -- '---\nreader:\n---\n'; cat "$RD/coddle.md"; } > "$RD/blank-reader.md"
printf '\xff\xfe# T\n\nbroken \xc3\x28 bytes. You have it. Let us go.\n' > "$RD/bytes.md"
printf -- '---\r\nreader: developer\r\n---\r\n' > "$RD/crlf-front.md"
printf '\xef\xbb\xbf---\nreader: CEO\n---\n# T\n\nYou have it.\n' > "$RD/bom.md"
printf -- '---\nreader: ""\n---\n# T\n\nYou have it.\n' > "$RD/quoted-reader.md"
printf -- '---\nreader: CEO\n' > "$RD/unclosed.md"
for f in empty front-only bad-table table-only no-newline blank-reader bytes crlf-front bom quoted-reader unclosed; do
  got=$(python3 "$H" --check "$RD/$f.md" 2>&1); code=$?
  case "$got" in *Traceback*) echo "FAIL odd input $f: traceback"; fail=1 ;; *) [ "$code" = 0 ] || [ "$code" = 1 ] && echo "ok   odd input: --check on $f does not crash" || { echo "FAIL odd input $f: exit $code"; fail=1; } ;; esac
  got=$(run "$RD/$f.md" odd1 2>&1)
  case "$got" in *Traceback*) echo "FAIL odd input $f: hook traceback"; fail=1 ;; *) echo "ok   odd input: the hook on $f does not crash" ;; esac
done
expect "odd input: an empty doc passes" "passes the doc check" "$(python3 "$H" --check "$RD/empty.md" 2>&1)"
expect "odd input: a blank reader line is judged for a developer" "the default for repo docs" "$(python3 "$H" --check "$RD/blank-reader.md" 2>&1)"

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

# Reader-aware mutations: each new rule, removed alone, turns its assertion red.
mut() { # NAME SED-EXPR: write the mutant; a sed that changes nothing is itself a failure
  sed "$2" "$H" > "$T/mut/hooks/mut-$1.py"
  if cmp -s "$H" "$T/mut/hooks/mut-$1.py"; then echo "FAIL MUTATION $1: the sed changed nothing"; fail=1; fi
}
runmut() { printf '{"session_id":"%s","tool_name":"Write","tool_input":{"file_path":"%s"}}' "$3" "$2" | PYTHONPATH="$(dirname "$H")" python3 "$T/mut/hooks/mut-$1.py"; }
mut nodense 's/^    return reader_class(text) != "non-engineer"/    return False/'
got=$(runmut nodense "$RD/dense.md" mu10)
printf '%s' "$got" | grep -q "internal ledger" && echo "ok   MUTATION: with every reader treated as a non-engineer, the dense doc is a ledger again" || { echo "FAIL nodense mutant: '${got:0:120}'"; fail=1; }
mut noledgerrelax 's/if text is not None and dense_reader(text) and not any(/if False and not any(/'
got=$(runmut noledgerrelax "$RD/dense.md" mu11)
printf '%s' "$got" | grep -q "internal ledger" && echo "ok   MUTATION: without the agent-marks rule, shas and file:line alone make a developer doc a ledger" || { echo "FAIL noledgerrelax mutant: '${got:0:120}'"; fail=1; }
mut noskimrelax 's/only=SKIM_TELLS_DENSE if dense_reader(text) else SKIM_TELLS/only=SKIM_TELLS/'
got=$(runmut noskimrelax "$RD/mech-dev.md" mu12)
printf '%s' "$got" | grep -q "only name code" && echo "ok   MUTATION: without the reader switch, a developer doc gets the code-names push" || { echo "FAIL noskimrelax mutant: '${got:0:120}'"; fail=1; }
mut nocoddle 's/^        if coddling_fires(cod):/        if False:/'
got=$(runmut nocoddle "$RD/coddle.md" mu13)
[ -z "$got" ] && echo "ok   MUTATION: without the coddling check the beginner-register doc is quiet" || { echo "FAIL nocoddle mutant still speaks: '${got:0:120}'"; fail=1; }
mut noconcrete 's/elif narrates and NARRATION.search(s) and not CONCRETE.search(s):/elif narrates and NARRATION.search(s):/'
got=$(runmut noconcrete "$RD/second-person-concrete.md" mu14)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: without the command-number-path exemption, a second-person reference doc is called coddling" || { echo "FAIL noconcrete mutant: '${got:0:120}'"; fail=1; }
mut nohistory 's/^    if history_fires(hist):/    if False:/'
got=$(runmut nohistory "$RD/history.md" mu15)
[ -z "$got" ] && echo "ok   MUTATION: without the draft-history check the narrated doc is quiet" || { echo "FAIL nohistory mutant still speaks: '${got:0:120}'"; fail=1; }
mut nothreshold 's/^CODDLE_MIN = 5 /CODDLE_MIN = 1 /'
got=$(runmut nothreshold "$RD/four.md" mu16)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: with the minimum removed, four such sentences in a long doc are called coddling" || { echo "FAIL nothreshold mutant: '${got:0:120}'"; fail=1; }

# The 18 Dec 2026 reader-parsing and precision fixes, each removed alone.
mut notengineer 's/^    if NOT_ENGINEER.search(r):/    if False:/'
got=$(runmut notengineer "$RD/nonreader-1.md" mu20)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: without the negation rule, 'non-engineer' reads as a developer and the plain doc is held" || { echo "FAIL notengineer mutant: '${got:0:120}'"; fail=1; }
mut spacereader 's/^    return value or None/    return value/'
got=$(runmut spacereader "$RD/space-reader.md" mu21)
printf '%s' "$got" | grep -q "explaining to a beginner" && ! printf '%s' "$got" | grep -q "the default for repo docs" && echo "ok   MUTATION: without the blank check, a spaces-only reader line counts as a named reader" || { echo "FAIL spacereader mutant: '${got:0:160}'"; fail=1; }
mut crlf 's/^NL = r"\\r?\\n"/NL = r"\\n"/'
got=$(PYTHONPATH="$(dirname "$H")" python3 -c '
import importlib.util, sys
sp = importlib.util.spec_from_file_location("g", sys.argv[1]); g = importlib.util.module_from_spec(sp); sp.loader.exec_module(g)
print(g.reader_of("---\r\nreader: CEO\r\n---\r\nbody"))' "$T/mut/hooks/mut-crlf.py")
[ "$got" = None ] && echo "ok   MUTATION: without the CRLF allowance, the reader line is lost" || { echo "FAIL crlf mutant: '${got:0:120}'"; fail=1; }
mut capital 's/re.MULTILINE | re.IGNORECASE)/re.MULTILINE)/'
got=$(runmut capital "$RD/capital-reader.md" mu23)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: without the case fold, Reader: is not read" || { echo "FAIL capital mutant: '${got:0:120}'"; fail=1; }
mut agentnarr 's/    narrates = reader_class(text) != "agent"/    narrates = True/'
got=$(runmut agentnarr "$RD/agent-guide.md" mu24)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: counting narration for an agent reader holds the directive guide" || { echo "FAIL agentnarr mutant: '${got:0:120}'"; fail=1; }
mut weform 's/|now you|so you|here you)/|we.(?:ll|re)|we will|let.s|now you|so you|here you)/'
got=$(runmut weform "$RD/we-plan.md" mu25)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: counting 'We will' and 'Let's' as narration holds the team plan" || { echo "FAIL weform mutant: '${got:0:120}'"; fail=1; }
mut nofact 's/            if not CARRIES_FACT.search(s):/            if True:/'
got=$(runmut nofact "$RD/nav-lines.md" mu26)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: without the flag-or-path exemption, notes that carry a fact are called coddling" || { echo "FAIL nofact mutant: '${got:0:120}'"; fail=1; }
mut navlines 's/^    r"|\\beverything below\\b", re.IGNORECASE)/    r"|^(?:see|read)\\b[^.]{0,40}\\bbelow\\b|\\bthe (?:next|following) (?:section|table) (?:shows?|lists?)\\b|\\beverything below\\b", re.IGNORECASE)/'
got=$(runmut navlines "$RD/nav-lines.md" mu31)
printf '%s' "$got" | grep -q "explaining to a beginner" && echo "ok   MUTATION: counting plain navigation lines (See ... below, The next section shows) holds the reference doc" || { echo "FAIL navlines mutant: '${got:0:120}'"; fail=1; }
mut ambiguous 's/^    r"|\\bchanges since the/    r"|\\bgot (?:it |this |that )?wrong\\b|\\byou called the\\b|\\bchanges since the/'
got=$(runmut ambiguous "$RD/dev-words.md" mu27)
printf '%s' "$got" | grep -q "own draft history" && echo "ok   MUTATION: restoring 'got wrong' and 'you called the' holds the developer doc" || { echo "FAIL ambiguous mutant: '${got:0:120}'"; fail=1; }
mut noversions '/versions? of this/d'
got=$(runmut noversions "$RD/narr-2.md" mu28)
[ -z "$got" ] && echo "ok   MUTATION: without the 'earlier versions of this doc' phrase the narration is missed" || { echo "FAIL noversions mutant still speaks: '${got:0:120}'"; fail=1; }
mut noquotes 's/QUOTED.sub(" ", body_of(text))/body_of(text)/'
got=$(runmut noquotes "$RD/quoted.md" mu29)
printf '%s' "$got" | grep -q "own draft history" && echo "ok   MUTATION: counting quoted phrases holds a doc that only cites them" || { echo "FAIL noquotes mutant: '${got:0:120}'"; fail=1; }

trash "$T" 2>/dev/null
exit $fail

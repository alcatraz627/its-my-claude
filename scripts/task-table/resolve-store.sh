#!/usr/bin/env bash
# resolve-store.sh: answer "which task store belongs to THIS live session?"
#
# THE PROBLEM. The store directory is named for the session that CREATED the
# tasks. A task list survives /clear, so the live session id usually does not
# name its own store: 231 stores exist on this machine and none of
# CLAUDE_CODE_SESSION_ID, CLAUDE_CODE_BRIDGE_SESSION_ID, the /private/tmp session
# dir, or any marker inside the store names the right one. Picking the most
# recently modified store is a race between concurrent sessions, and it rendered
# agents each other's queues (owner report 2026-08-16).
#
# THE FIX IS TO RESOLVE BY CONTENT, NOT BY NAME. Ask which store actually
# contains the tasks this session has been touching. The live transcript records
# every task subject the session created or updated; exactly one store contains
# them. That is self-verifying in a way no id-matching can be: a wrong answer
# would require another session to hold the same task subjects.
#
# Two id-leaking artifacts were considered and REJECTED as primary signals:
#   - subagent ids of the form <agent>@session-<sid8>. In this very session those
#     resolve to 83b4de86, a DIFFERENT session's store, because unmatched
#     harness-internal subagents land in the transcript. Trusting it reproduces
#     the bug with more confidence.
#   - background-task output paths under the store uuid. Correct when present,
#     but only exists if a background task ran this session.
# Content-matching needs neither and is checked against both below.
#
# WHAT THE EXPLAIN FIGURE ACTUALLY MEASURES, established 2026-08-16 by a peer and
# reproduced here. "75 of 75 subjects" looks like a statement about the resolver.
# It is substantially a statement about the TRANSCRIPT'S RECENT CONTENTS, because
# the harness periodically re-echoes the whole task list into the transcript. Every
# echo refreshes every subject, however old, into the 900KB tail. Measured on this
# machine: a task from a PREVIOUS session appeared 4 times in the last 900KB while
# a task created an hour earlier appeared 5. Age does not predict tail presence.
#
# Two consequences. The tail-starvation case (a store whose subjects all predate
# the window) is MASKED by this, not disproven, and a session where the echo is
# quiet gets no replenishment. And a high score is a poor health signal: a
# resolver that could not find old subjects at all would score identically while
# the echo is running.
#
# Usage: resolve-store.sh                  print the store dir, or exit 4
#        resolve-store.sh --explain        show the evidence
#        resolve-store.sh --as-session <sid>
#            Resolve AS IF that session were live. Exists because the starvation
#            case above cannot otherwise be tested: the resolver answers for the
#            live session, and nobody can be a session from June. Also useful for
#            inspecting another session's store without guessing.
#        resolve-store.sh --contains-task <subject>
#            Print the one store that holds a task with exactly this subject.
#            TaskCreate returns the new task, and the store is by definition the
#            directory that holds it, so this is an assertion where the content
#            match is an inference. Exit 4 with a reason when no store, or more
#            than one, holds it. The bare run uses the same assertion first, fed
#            from the TaskCreate calls in the live transcript, and only falls
#            back to content-matching when those subjects do not settle it.
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"

EXPLAIN=0; AS_SESSION=""; CONTAINS=""; HAVE_CONTAINS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --explain)    EXPLAIN=1; shift ;;
    --as-session) AS_SESSION="${2:-}"; shift 2 ;;
    --contains-task) HAVE_CONTAINS=1; CONTAINS="${2:-}"; shift $(( $# > 1 ? 2 : 1 )) ;;
    *)            shift ;;
  esac
done

# CACHE moved out of ~/.claude/tasks on 2026-09-04: the live session's own entry
# kept being swept from there while everything outside that directory survived.
# Reasoning and evidence in task-table.sh beside its PIN_DIR. Legacy read kept.
G="$HOME/.claude"; TASKS="$G/tasks"; CACHE="$G/tasks-pins"; CACHE_LEGACY="$TASKS/.live-session-map"
LIVE="${CLAUDE_CODE_SESSION_ID:-}"

# --as-session substitutes the identity but NOT the cache: a probe of somebody
# else's session must not write into the live session's mapping, and must not be
# answered from it either. Skipping the cache also makes every probe a cold
# derive, which is the only kind worth measuring.
NO_CACHE=0
if [ -n "$AS_SESSION" ]; then
  # Accept a full uuid or an 8-char prefix; expand a prefix to the real id so the
  # transcript glob can find it.
  if [ "${#AS_SESSION}" -le 8 ]; then
    _m=$(fd -e jsonl "^${AS_SESSION}" "$G/projects" 2>/dev/null | head -1)
    [ -n "$_m" ] && AS_SESSION=$(basename "$_m" .jsonl)
  fi
  LIVE="$AS_SESSION"; NO_CACHE=1
fi

if [ "$HAVE_CONTAINS" = 1 ]; then
  [ -n "$CONTAINS" ] || { echo "resolve-store: --contains-task needs a subject" >&2; exit 4; }
  CONTAINS="$CONTAINS" TASKS="$TASKS" python3 - <<'PY'
import json, os, pathlib, sys
want = os.environ["CONTAINS"].strip()
hits = []
for d in sorted(pathlib.Path(os.environ["TASKS"]).glob("session-*")):
    for f in d.glob("*.json"):
        try: subj = (json.load(open(f)).get("subject") or "").strip()
        except Exception: continue
        if subj == want:
            hits.append(d); break
if len(hits) == 1:
    print(hits[0]); sys.exit(0)
if not hits:
    print(f"resolve-store: no store holds a task with the subject {want!r}", file=sys.stderr)
else:
    print(f"resolve-store: {len(hits)} stores hold a task with the subject {want!r}, so it does not name one:", file=sys.stderr)
    for h in hits: print(f"    {h.name}", file=sys.stderr)
sys.exit(4)
PY
  exit $?
fi

LIVE8="${LIVE:0:8}"
[ -n "$LIVE8" ] || { echo "resolve-store: no CLAUDE_CODE_SESSION_ID (and no --as-session)" >&2; exit 4; }

# 1. A store literally named for the live session: free when it holds rows.
#    When it is EMPTY it is held back as the last resort instead of returned. A
#    resumed session has one of these while its real rows live in the store that
#    created them, and returning the empty one first told two peers on
#    2026-09-05 that their queue was done (task #54). Content gets to answer
#    first; the empty store wins only when nothing else can.
SELF=""
if [ -d "$TASKS/session-$LIVE8" ]; then
  if [ -n "$(ls "$TASKS/session-$LIVE8"/*.json 2>/dev/null)" ]; then
    [ "$EXPLAIN" = 1 ] && echo "resolved by: live session id names a store" >&2
    printf '%s' "$TASKS/session-$LIVE8"; exit 0
  fi
  SELF="$TASKS/session-$LIVE8"
fi

# 2. Cache. Written by step 3, not by hand. Verified before use, because a
#    cached answer that has since been deleted must not silently win.
if [ "$NO_CACHE" = 0 ]; then
  for _cd in "$CACHE" "$CACHE_LEGACY"; do
    [ -r "$_cd/$LIVE8" ] || continue
    c=$(cat "$_cd/$LIVE8" 2>/dev/null)
    if [ -n "$c" ] && [ -d "$TASKS/session-$c" ]; then
      [ "$EXPLAIN" = 1 ] && echo "resolved by: cached content-match ($c)" >&2
      printf '%s' "$TASKS/session-$c"; exit 0
    fi
  done
fi

# 3. Content-match against the live transcript, then cache the result.
# stderr is dropped normally so a python traceback cannot corrupt the answer, but
# --explain has to let it through: the explain line is printed on stderr from
# inside the heredoc, so a blanket 2>/dev/null meant --explain could only ever
# describe a CACHED hit and went silent on the fresh content-match it exists to
# describe. Found 2026-08-16 while verifying the peer's case.
[ "$EXPLAIN" = 1 ] && PYERR=/dev/stderr || PYERR=/dev/null
OUT=$(LIVE="$LIVE" TASKS="$TASKS" EXPLAIN="$EXPLAIN" python3 - <<'PY' 2>"$PYERR"
import json, os, pathlib, re, subprocess, sys
live = os.environ["LIVE"]; tasks = pathlib.Path(os.environ["TASKS"])
explain = os.environ["EXPLAIN"] == "1"
# Find the transcript in ANY project, not just this one. The path used to be
# hardcoded to projects/-Users-alcatraz627--claude, so content-matching worked
# only for sessions whose cwd was ~/.claude and returned nothing for the other
# 83 project directories on this machine. A peer in
# projects/-Users-alcatraz627-Code-Versable-automation hit it on 2026-08-16:
# their store held 75 tasks and was findable by content, but the resolver never
# looked at their transcript. Glob, then take the newest if a session id somehow
# appears twice.
projects = pathlib.Path.home()/".claude"/"projects"
cands = sorted(projects.glob(f"*/{live}.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
if not cands: sys.exit(1)
tx = cands[0]
# Read the WHOLE transcript. This used to be a 900KB tail, on the theory that
# recent task activity is enough and a transcript can be megabytes. Both halves
# of that theory were wrong, and measuring took one command.
#
# Cost: on the largest transcript on this machine, 55MB, a full scan and a 900KB
# tail both complete in 0.02s. The window bought nothing, because this is a
# linear scan and the file is not large by scanning standards.
# Benefit: the same 55MB file yields 109 unique subjects whole against 66 from
# the tail. The window was discarding 40% of the available evidence.
#
# What made the loss invisible: the harness periodically re-echoes the entire
# task list into the transcript, so old subjects keep reappearing in the tail and
# a score can look perfect while real subjects are being dropped. Measured across
# 12 sessions before this change, every transcript at or above 12MB was losing
# subjects (18MB scored 62/67) while the score still read as healthy.
blob = tx.read_text(errors="replace")

# UNESCAPE the transcript side before comparing. The two sides of this comparison
# read the same string through different decoders: the transcript is scraped with
# a regex, so a subject arrives with its JSON escapes intact (\" and \\), while
# the store side goes through json.load, which resolves them. A subject
# containing a quote therefore never matched itself.
#
# This was mis-diagnosed once and the wrong diagnosis was expensive, so it is
# worth naming: the symptom was "N of M subjects" where M-N grew with transcript
# size, which looks exactly like a tail-window starving the scrape. It was not.
# Removing the window made the miss count go UP, because reading more transcript
# surfaced more quote-bearing subjects that could not match. The number was
# measuring escape mismatches the whole time.
# This is rules/testing.md [escaped-selector-grep-false-negative] in the wild.
def _unescape(s):
    try:
        return json.loads('"' + s + '"')
    except Exception:
        # Truncated mid-escape by the {12,60} bound; fall back to the common pair.
        return s.replace('\\"', '"').replace('\\\\', '\\')

# PREFERRED RUNG: assertion from TaskCreate. A TaskCreate this session made put
# its task in exactly one store, so a subject that exactly one store holds names
# that store with no margin to argue about. Echoed subjects (the harness
# re-prints the whole list) are NOT used here: only the session's own creates
# are assertions. If the creates point at two stores, or none still exist (a
# completed task's file is reaped), fall through to the content match below.
created = set()
for line in blob.splitlines():
    if '"name":"TaskCreate"' not in line: continue
    try: msg = json.loads(line).get("message", {})
    except Exception: continue
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list): continue
    for part in content:
        if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") == "TaskCreate":
            subj = ((part.get("input") or {}).get("subject") or "").strip()
            if subj: created.add(subj)
if created:
    owners = {}
    for d in tasks.glob("session-*"):
        for f in d.glob("*.json"):
            try: subj = (json.load(open(f)).get("subject") or "").strip()
            except Exception: continue
            if subj in created: owners.setdefault(subj, set()).add(d.name)
    unique = {next(iter(v)) for v in owners.values() if len(v) == 1}
    if len(unique) == 1:
        only = next(iter(unique))
        if explain:
            print(f"resolved by: task-assertion, {sum(1 for v in owners.values() if len(v) == 1)} of {len(created)} created subjects found only in {only}", file=sys.stderr)
        print("ASSERT " + only.replace("session-", ""))
        sys.exit(0)
    # A finished task's file is cleared away. None of this session's own left means its
    # list is done, and somebody else's list is not the next one.
    if not owners:
        print("FINISHED")
        sys.exit(0)

subs = {_unescape(s)[:60] for s in re.findall(r'"subject":"((?:[^"\\]|\\.){12,60})', blob)}
if len(subs) < 2: sys.exit(1)          # too little evidence to be decisive
scores = []
for d in tasks.glob("session-*"):
    have = set()
    for f in d.glob("*.json"):
        try: s = (json.load(open(f)).get("subject") or "")[:60]
        except Exception: continue
        if s: have.add(s)
    if not have: continue
    hits = sum(1 for s in subs if any(s[:40] in h or h[:40] in s for h in have))
    if hits: scores.append((hits, d.name))
scores.sort(reverse=True)
if not scores: sys.exit(1)
top = scores[0]
runner = scores[1][0] if len(scores) > 1 else 0
# Decisive means: a real number of matches AND at least double the runner-up.
# A near-tie is exactly the ambiguity that produced the original bug, so it
# fails closed rather than picking one.
if top[0] < 2 or top[0] < 2 * max(runner, 1) and runner > 0: sys.exit(1)
if explain:
    print(f"resolved by: content-match, {top[0]} of {len(subs)} subjects, runner-up {runner}", file=sys.stderr)
print(top[1].replace("session-", ""))
PY
)
HOW="content-match"
case "$OUT" in ASSERT\ *) HOW="task-assertion"; OUT="${OUT#ASSERT }" ;; esac
if [ "$OUT" = FINISHED ]; then
  if [ -n "$SELF" ]; then
    [ "$EXPLAIN" = 1 ] && echo "resolved by: live session id names a store (empty; every task this session made is finished)" >&2
    printf '%s' "$SELF"; exit 0
  fi
  echo "resolve-store: session ${LIVE8} finished every task it made, so its list is empty." >&2
  exit 4
fi
if [ -n "$OUT" ] && [ -d "$TASKS/session-$OUT" ]; then
  [ "$NO_CACHE" = 0 ] && { mkdir -p "$CACHE" 2>/dev/null && printf '%s' "$OUT" > "$CACHE/$LIVE8" 2>/dev/null && printf '%s' "$HOW" > "$CACHE/$LIVE8.by" 2>/dev/null || true; }
  printf '%s' "$TASKS/session-$OUT"; exit 0
fi

# 4. Nothing decisive. Fail closed, but SAY SO on stderr.
#
# This used to exit 4 with empty stdout and empty stderr. task-table.sh prints a
# good refusal of its own, so the silence was invisible until a peer called this
# script directly on 2026-08-16 and got nothing at all back. Failing closed is
# right; failing closed WITHOUT A WORD leaves the caller unable to tell a refusal
# from a crash, and `STORE=$(resolve-store.sh)` then builds ~/.claude/tasks//
# out of an empty variable. A refusal owes the caller its reason.
#
# Before refusing: the empty store named for this session, if rung 1 held one
# back. It is a real answer (the session can add rows to it) and it is labelled
# for what it is, so the caller never mistakes it for a content match.
# An empty own-store is not returned while a populated store stamped with this
# project exists: that is the inherited-store shape, and the empty answer went
# into an agent's context as "the queue is empty" under a trust-this instruction
# (forge-console, 2026-09-08). ONE stamped store is the project's queue and is
# returned; two or more are named as candidates and refused.
PROOT=$(git -C "$PWD" rev-parse --show-toplevel 2>/dev/null); [ -n "$PROOT" ] || PROOT="$PWD"
SAME=""
for d in "$TASKS"/session-*/; do
  d="${d%/}"; [ -s "$d/.project" ] || continue
  [ "$(cat "$d/.project")" = "$PROOT" ] || continue
  # A list nobody touched for a week belongs to work that ended, not to whoever comes next.
  [ -n "$(find "$d/" -name '*.json' -mtime -7 2>/dev/null)" ] || continue
  SAME="$SAME $(basename "$d")"
done
# Exactly ONE populated store stamped with this project is a decisive answer,
# not a candidate: it is the project's queue, whichever session created it
# (csync, 2026-09-08: three candidates offered by recency while every open row
# carried the project's own domain). Two or more stamped stores still refuse.
# ~/.claude is the global config dir, not one project's queue: many unrelated
# streams keep stores stamped with it (catchup's CWD-trap rule says the same),
# so the stamp never picks there.
if [ "$PROOT" != "$HOME/.claude" ] && [ "$(printf '%s\n' $SAME | rg -c .)" = "1" ]; then
  ONLY=$(printf '%s' "$SAME" | tr -d ' ')
  [ "$EXPLAIN" = 1 ] && echo "resolved by: the one populated store stamped with this project ($ONLY); no transcript match, own store empty or absent" >&2
  [ "$NO_CACHE" = 0 ] && { mkdir -p "$CACHE" 2>/dev/null && printf '%s' "${ONLY#session-}" > "$CACHE/$LIVE8" 2>/dev/null && printf 'project-stamp' > "$CACHE/$LIVE8.by" 2>/dev/null || true; }
  printf '%s' "$TASKS/$ONLY"; exit 0
fi
if [ -n "$SELF" ] && [ -n "$SAME" ]; then
  echo "resolve-store: session ${LIVE8}'s own store is empty, and these populated stores are stamped with this project:" >&2
  for s in $SAME; do echo "    $s" >&2; done
  echo "  One is probably yours, inherited from an earlier session. Pin it: bash ~/.claude/scripts/task-table/task-table.sh --pin <sid8>" >&2
  echo "  A genuinely new session with no tasks yet adds its first row instead: bash ~/.claude/scripts/task-table/task.sh --new add \"<subject>\"" >&2
  exit 4
fi
if [ -n "$SELF" ]; then
  [ "$EXPLAIN" = 1 ] && echo "resolved by: live session id names a store (empty; nothing matched by content)" >&2
  printf '%s' "$SELF"; exit 0
fi
echo "resolve-store: no decisive match for session ${LIVE8}." >&2
echo "  Content-matching needs >=2 task subjects in this session's transcript and one" >&2
echo "  store holding at least double the runner-up. A store INHERITED from a previous" >&2
echo "  session will not match, because nothing typed this session names it." >&2
echo "  Pin it directly:  task-table.sh --session <sid8>   ·  stores: ls ~/.claude/tasks/" >&2
exit 4

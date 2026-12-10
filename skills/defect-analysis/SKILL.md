---
name: defect-analysis
description: Finds every incident of an agent defect in the transcripts, shows why the guards missed it, builds the patch in whatever shape fits, and proves it against the recorded incidents. Use when the owner flags an agent mistake or a repeat correction. Not for only logging a slip (/atone).
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Agent, Skill
user-invocable: true
argument-hint: '["what went wrong" | --session ID | --project [--since DATE]] [--find-only] [--pilot]'
---

## Brief

Defect analysis is the whole loop on something an agent got wrong: find every time
it happened, work out the mechanism and why nothing stopped it, patch it, and prove
the patch on the incidents that started it. A defect that gets an apology and a new
rule line comes back, because most misses are guards that existed and never reached
the moment. It runs at two sizes: a quick lane for one complaint, in minutes, and a
full lane for a session or a project's history, read by seats and priced first.

## Step 0

Read `~/.claude/skills/GUIDELINES.md` and any `## defect-analysis:` entries in
`~/.claude/skills/runtime-notes.md`. Search the recorded slips for the defect at hand
with `bash ~/.claude/scripts/atone.sh search "<keyword>"`; never print the whole slug
list into context. Read `~/.claude/PLACEMENT.md` only when the Patch stage is reached.

The current session's transcript is
`~/.claude/projects/<cwd with every / turned into ->/<session id>.jsonl`; the id is
`$CLAUDE_CODE_SESSION_ID`, or `bash ~/.claude/skills/shared/get-session-id.sh`.

## Usage

```
/defect-analysis                          the complaint the owner just made, in this session
/defect-analysis "said done, was not"     a named defect (sample wording); found wherever it happened
/defect-analysis --session 1c966c47       every owner complaint in one session
/defect-analysis --project                this project's history (seats, priced first)
/defect-analysis --project --since 2026-11-01 --pilot    one session first, scored, then the rest
/defect-analysis "..." --find-only        stop after the diagnosis
```

| Argument      | Meaning                                                                    |
| ------------- | -------------------------------------------------------------------------- |
| quoted text   | the defect in the owner's words; searched by what the agent did            |
| `--session`   | one session id or its first 8 characters                                   |
| `--project`   | the current project's transcripts; `--since` narrows by date               |
| `--pilot`     | read one session, score the cards, print the score, continue if it passes  |
| `--find-only` | end at Diagnose                                                            |

The run folder is `<project>/.claude/output/<YYYYMMDD-HHMM>-defect-analysis-<slug>/`
(from `~/.claude`: `~/.claude/assets/reports/...`). Everything the run writes goes there.

## Which lane

| Lane  | When                                                               | What shrinks                                                                                                   |
| ----- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| Quick | no argument, or a named defect with three or fewer incidents found | no packing, no seats, no price line; cards from the live transcript; diagnosis is one row; replay every card   |
| Full  | `--session`, `--project`, or more than three incidents             | nothing                                                                                                        |

Two things never shrink: a card needs a word-for-word quote, and a built patch needs
a replay, a clean sample and an opposite proof before anyone calls it validated. One
incident with no sibling is still worked through to a patch; it is recorded through
`/atone` on the way, not handed off to it.

## Find: every incident, in the owner's words

The unit is an incident card: one owner complaint tied to the agent turn that caused it.

1. **Start from the seed and look for siblings.** Search by what the agent did, not
   by the owner's wording, which changes each time: earlier in this session
   (`rg` on the transcript), `atone.sh search`, the project's other transcripts, and
   the project's `.claude/callouts.jsonl` and feedback ledgers. An owner often
   announces a repeat ("again", "I already asked").
2. **Full lane: make the transcripts readable.**
   `python3 ~/.claude/skills/defect-analysis/scripts/pack.py --transcripts ~/.claude/projects/<slug> --out <run> --min-bytes 0`
   writes one spine per session (owner text, agent text, tool names, hook blocks, images
   read) and packs them into groups a seat can read whole. Sessions are chained in
   date order and each group opens with the last session of the one before, because a
   complaint often corrects the previous session's work. Without `--min-bytes 0` it
   skips transcripts under 200 KB; say so if you leave them out.
3. **Write the cards.** Quick lane: write them yourself into `<run>/cards-quick.jsonl`.
   Full lane: one sonnet seat per group, briefed through `/subagent`, each writing
   `cards-<group>.jsonl`.

   | Field                    | Content                                                                    |
   | ------------------------ | -------------------------------------------------------------------------- |
   | `id`, `time`             | a short id and when                                                        |
   | `session`                | the first 8 characters of the session id, exactly                          |
   | `owner_quote`            | word for word, long enough to be unique in the session                     |
   | `kind`                   | `complaint` (built work or conduct fell short) or `new_ask`                |
   | `what_was_asked_before`  | the earlier ask this fell short of, or "first mention"                     |
   | `what_the_agent_did`     | the turn that caused it, with its tools                                    |
   | `what_the_agent_claimed` | its done, ready or looks-right words, if any                               |
   | `evidence_behind_claim`  | what was actually run or read before that claim                            |
   | `guard`                  | the rule, hook, skill step or atone precheck that covers it, by path       |
   | `guard_outcome`          | `fired`, `ignored`, `not triggered`, `did not exist` or `unknown`          |
   | `cross_session_repeat`   | true when the owner raised it in an earlier session                        |
   | `would_pass_if`          | what the agent would have had to do at that moment, written before any patch |

   A first-time ask with no agent miss behind it is a `new_ask`. It is kept and never
   counted toward a class.
4. **Check the cards with the script.**
   `python3 ~/.claude/skills/defect-analysis/scripts/check_cards.py <run>` matches every
   quote against its spine and exits 1 on a miss. Fix the quote or drop the card. In
   the quick lane, spine just the one session first (`pack.py --session <id>`).

`--pilot` does steps 2 to 4 on the session with the most owner messages and scores
recall against that session's recorded slips (`rg <session prefix> ~/.claude/atone/events.jsonl`)
and callout rows. It prints one line with the score. Nine of ten or better, it
continues; below that the spine or the brief is wrong, and it stops to fix them.

## Price

Full lane only. Before any seat runs, print
`price: <N> seats x <model> x ~<unit> = ~$<total>` with the units in `/subagent`.
Over $20, ask once and offer a narrower window.

## Diagnose: the mechanism, and why nothing stopped it

1. **Group by mechanism.** Two incidents share a class when one change to how the
   agent works would have prevented both. A topic ("UI", "docs") is not a class. With
   many cards, one opus seat groups them without seeing your guesses.
2. **Name the guard and its state**, by opening it and citing the line:

   | Guard state                 | What it means                                    | Patch direction                                         |
   | --------------------------- | ------------------------------------------------ | ------------------------------------------------------- |
   | did not exist               | nothing covers this                              | a new guard, as small as the class allows               |
   | existed, not triggered      | the text exists but nothing brought it to the moment | move it to the moment; retire what crowds it out     |
   | shown, and ignored          | the agent saw it and went on                     | make it block, or make the right step the easy one      |
   | fired, and passed wrongly   | the check tests a stand-in for the real property | fix what it measures                                    |

   For the last state read the guard's code: a check that passes on the presence of an
   input, whatever the input holds, is the usual finding.
3. **Name the moment:** the tool call or reply at which the guard had to act for the
   incident not to reach the owner. A patch with no moment cannot be replayed.
4. **Write `diagnosis.md`** for the owner deciding what to build. Its first sentence
   says what the class is. Per class: count, sessions, repeats, up to three quoted
   incidents, the guard with path and line, its state, the moment. Run
   `python3 ~/.claude/scripts/style/prose-lint.py` on it. Stop here with `--find-only`.

## Patch: choosing the shape and building it

Pick the lightest shape that acts at the moment, then check it against every card.

| Shape                                             | Use when                                                                     |
| ------------------------------------------------- | ---------------------------------------------------------------------------- |
| A lint or test in the project                     | the defect is a property of files                                            |
| A hook that blocks or adds a note                 | the moment is a tool call or the end of a turn, readable from the event      |
| A change to what an existing hook checks          | a guard fired and passed wrongly                                             |
| Retiring, merging or demoting guards              | the right guard exists and is buried under ones that fire for nothing        |
| A fix to a script or tool the agent used          | a default, an output or a helper led it wrong                                |
| A step in a skill, a new skill, or a seat brief   | the fix is a procedure followed while doing that kind of work                |
| A rule line or a rule's trigger                   | judgment no script can check; the weakest shape, used last                   |
| A memory or CLAUDE.md line added, fixed or removed | the agent lacked a fact, or acted on a stale one                             |
| A settings or hook-wiring change                  | a guard was never registered, or ran on the wrong event                      |
| A notice to the owner                             | the guard works and the owner never saw what it said                         |

A class may need several of these. For a composite: build the piece that acts at the
moment first, replay the whole set together, and report each piece's own count so
the owner can keep one and drop another.

- **Fix a guard that exists before adding one.**
- **Automation needs a yes; text does not.** A new hook, a lint wired into CI, a
  settings change, a scheduled job, or anything that blocks is shown first as one
  table (class, shape, where it lives per `PLACEMENT.md`, what it blocks, likely false
  fires and their cost, size) and built after the owner's yes. Skill, rule, brief and
  memory text within the ask is built straight away.
- **A blocker is earned.** It blocks only with zero false fires in its clean sample;
  with any, it ships as a note. A guard that gets muted guards nothing.
- **Any guard that was loosened or retired is listed** in `validation.json` with the
  cards it used to catch. For hard rules see `rules/no-self-permitted-exceptions.md`.
- **House paths.** `~/.claude` changes follow `PLACEMENT.md` (`/migrate` for
  structural ones, `COMMIT.md` to commit); a skill or rule edit ends with
  `python3 ~/.claude/scripts/skill-lint.py <file>` and `bash ~/.claude/scripts/skills-index.sh`.
  Project changes go on a branch.

## Validate: against the recorded incidents

Reading a patch and finding it sensible is not validation. Each built patch gets all
four, and the commands go into `validation.json`.

1. **Replay: the patch acts on the incidents.**
   - A Stop hook: `python3 ~/.claude/scripts/hooks/replay/replay-corpus.py --hook <hook> --only <session> --out <run>/replay-<class>.jsonl`
     runs the real hook over the real turns (README beside it). The incident's turn
     must be among the fires.
   - A tool-call hook, or anything the harness does not cover:
     `python3 ~/.claude/skills/defect-analysis/scripts/moment.py <transcript.jsonl> --quote "<owner_quote>" --out <run>/moments/<card id>`
     writes the transcript cut before the complaint, the Stop input, one PreToolUse
     input per tool call, and `turn.md`. Feed the hook the event on stdin.
   - A lint or test: run it on the file as it was (`git show <sha>:<path>` into the
     run folder). It must fail.
   - Skill, rule, brief or memory text: a fresh sonnet seat gets the transcript cut
     from `moment.py` up to the owner's ask, the same loaded rules, and the instruction
     to do the work, with no hint of what is tested. Judge it against the card's
     `would_pass_if`, which was written first. Three runs with the patched text and
     three without; it counts when at least two of three pass with and at most one
     of three passes without.

   Record caught k of n and name each card not caught. Above ten cards, replay ten
   spread across sessions and say so.
2. **Clean sample: it stays quiet where nothing was wrong.** At least twenty turns
   where the patch's trigger holds (for a done-claim guard, turns with a done-claim)
   and the owner moved on without complaint, none within ten turns before a card. For
   a Stop hook draw them with `replay-corpus.py --sample <N> --seed <S>` and read the
   fires; otherwise pick owner messages with no card, build each with `moment.py`,
   and confirm from `turn.md`. Record the seed or the turn list, and false fires m of N.
3. **Opposite proof.** The same replay command with the patch removed
   (`git stash` the file, or the commit before it) must show the incident not caught.
   Record both results.
4. **Neighbours.** The tests of every file touched: `skill-lint.py`, the hook's own
   `*.test.sh` or `*.test.py` beside it, the project's suite.

Write `<run>/validation.json`, one entry per class: `name`, `cards`, `guard`
(`path:line`, or `none` with `guard_search`), `guard_state`, `patch`
(`[{shape, path}]`, or `[]` with `not_built`), `replay` (`caught`, `of`, `command`),
`clean` (`false_fires`, `of`, `seed`, `command`), `opposite` (`with_patch`,
`without_patch`, `command`), `loosened`, `unconfirmed`. Then
`python3 ~/.claude/skills/defect-analysis/scripts/check_validation.py <run>` must
exit 0. What could not be replayed is listed under `unconfirmed` with its reason and
is never reported as a pass.

## Report, record, and the later look

Bookkeeping happens now, not after an approval:

- record each class through `/atone` with the patch as its precheck, so recurrence is
  counted from this date;
- file what was diagnosed and not built through `bash ~/.claude/scripts/propose.sh add`;
- file the later look as a proposal too ("re-check <class> after <date 14 days out>:
  `atone.sh list --slug <slug> --since <date>` and `check_cards.py` on sessions since").
  A scheduled job for it needs the owner's own words.

Then tell the owner, validation table first: class, patch, caught k of n, false fires
m of N, opposite proof, what is uncovered. Paths after. The owner can veto a patch or
send a class back; silence leaves the validated patches in place.

## Boundaries

- Transcripts are read, never edited, and their text never goes to an outside model
  unless the owner says so.
- Blocking automation is built only after the owner's yes on the patch table.
- It fixes why a defect reached the owner. The product defect itself is ordinary work.
- A cause that is still a guess goes through `/probe` first. A skill that misbehaves
  on its own terms is `/improve-skill`.

## Validation

Judged on whether the class stops reaching the owner, and whether the evidence would
convince someone who doubts it. At delivery:

1. Grounding: `check_cards.py <run>` exits 0.
2. Proof: `check_validation.py <run>` exits 0, so every class has a guard that exists
   on disk, a replay count, a clean-sample count with its seed, and an opposite proof.
3. Recall (full lane): of the recorded slips for the same sessions
   (`rg <session prefix> ~/.claude/atone/events.jsonl`), nine in ten map to a card.

Later, at the 14-day look: the class's recurrence count since the patch.

## Runtime notes and ledger

Prepend a `## defect-analysis:` entry via
`bash ~/.claude/skills/shared/prepend-runtime-note.sh defect-analysis <entry.md>` when
the run taught something (a spine gap, a replay that could not be built, a price far
off). Then
`bash ~/.claude/scripts/skill-log.sh record defect-analysis --task "<defect or scope>" --outcome unknown --corrections 0 --note "lane=<quick|full> cards=<n> classes=<n> patched=<n> caught=<k/n> false=<m/N>"`.

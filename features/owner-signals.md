---
brief: Owner signals notice when the owner's own words mean something should be captured now (a feedback list, a status ask, a goodbye, being on the phone), from one table of signals that grows by adding rows.
triggers:
  - tool:owner-signals
  - topic:owner-signals
  - topic:callouts
  - phrase:"owner signal"
  - phrase:"add a signal"
related:
  - features/hinter-pipeline.md
  - skills/callouts/SKILL.md
  - scripts/hooks/heed-writeback.sh
  - features/gcc-topic.md
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 90
---

# Owner signals

Some things the owner says should be written down the moment they are said, or they get lost under the next hour of work. Owner signals notice those words and tell the agent what to record and where.

- Nothing is blocked, and no prompt is changed.
- The agent reads one line of advice.

## What runs today

| Signal | Fires on | Tells the agent | Heed counts when | Status |
|---|---|---|---|---|
| `feedback-list` | four or more list lines or three or more pictures typed by the owner; "ignored my callout" | record each point as its own task, and end with each one done, not done or disagreed | the task list gains a task | canary until 5 Jan 2027 |
| `status-ask` | "what all is left", "status update", "full task list", "what do you need from me" | one short table: done, left, needs the owner with commands | not measured | canary until 5 Jan 2027 |
| `away-said` | "going to bed", "I'll be gone", "while I'm asleep" | say what only they can do now, then run `/away` | the agent calls the away skill | canary until 5 Jan 2027 |
| `on-phone` | "I'm on my phone", "access via claude mobile" | ask with the question tool, give links that open there | not measured | canary until 5 Jan 2027 |
| `save-in-gcc` | "note this in gcc", "rule in gcc", "put it in the gcc animation guide" and similar | pick the home from `PLACEMENT.md`, add it to `LOOKUP.md`, reply with the path | not measured: no heed check fits a file edit | canary until 5 Jan 2027 |

Replayed over 698 lines the owner typed from 8 to 22 December: `feedback-list` 76, `status-ask` 54, `away-said` 10. About one in five `away-said` hits was a question about being away, not a goodbye. The first review asks whether feedback lists that nobody recorded fell from 35 in two weeks to under 10.

`save-in-gcc` caught 17 of 17 saves in the month it was written from and 21 of 29 in 95 older messages held back from it. It fired wrongly on 6 of the 95 at first, and on 4 once "tagged" and "writing instructions" stopped counting as saves. `scripts/gcc-topic/topics.py` reads its patterns too, so a save never brings up a topic's guides: run both test files after changing them.

## How it works

```
owner prompt
    │
    ▼
hint-injector.sh  (UserPromptSubmit; skips automated prompts)
    │  runs every hinter in ~/.claude/hinters/, in order
    ▼
39-owner-signals.sh ──► scripts/owner-signals/signals.py match
                              │  for each entry in signals.json:
                              │    skip pattern?  → no fire
                              │    match pattern? → fire, unless the
                              │                     session hit its cap
                              ▼
               hint line to the agent · row in logs/owner-signals.jsonl
               · heed check armed through heed-writeback.sh
```

The engine never changes when a signal is added. A broken table prints nothing, so it can never block a prompt.

| Part | Path | What it is |
|---|---|---|
| Signal table | `~/.claude/scripts/owner-signals/signals.json` | one entry per signal, the only file a new signal touches |
| Engine | `~/.claude/scripts/owner-signals/signals.py` | `match` (from the hinter), `check "text"` (dry run), `lint` |
| Hinter | `~/.claude/hinters/39-owner-signals.sh` | hands the prompt to the engine |
| Tests | `~/.claude/scripts/owner-signals/signals.test.py` | real incident words that must fire, ordinary asks that must not |
| Fire log | `~/.claude/logs/owner-signals.jsonl` | which signal fired, in which session, on what words |
| Heed | `~/.claude/hooks/warn-events.jsonl`, hook `owner-signals` | fire rows from the injector, heed rows from `heed-writeback.sh` |
| Per-session counts | `~/.claude/.turn-state/owner-signals-<session>.json` | enforces each signal's cap |

## Adding a signal

1. Find the miss. A signal earns its place from a real case where the owner said something and nobody captured it. Write that case into `why`.
2. Add an entry to `signals.json`:

   | Field | Required | Meaning |
   |---|---|---|
   | `id` | yes | short, kebab-case, unique |
   | `why` | yes | the incident it comes from |
   | `match` | yes | regex list, matched against the lower-cased prompt; any one fires. Pastes, code blocks and agent messages are taken out first |
   | `points` | no | `{ "lines": 4, "pictures": 3 }`: fires on the shape of the message, at either count |
   | `skip` | no | regex list; any one stops the fire, even when a match hits |
   | `hint` | yes | the one line the agent reads; start it with `[owner-signal]` and end it with the mute |
   | `per_session` | yes | most fires in one session |
   | `heed` | no | `{ "check": ..., "arg": ... }`, one of the checks `heed-writeback.sh` knows |
   | `owner_ruling`, `review_by` | no | the owner's words that approved it, and when it is reviewed |

3. Add the owner's real words to `signals.test.py` as must-fire cases, and two or three ordinary prompts that share its words as must-stay-quiet cases.
4. Run `python3 ~/.claude/scripts/owner-signals/signals.py lint` and the test file.
5. Replay it over two weeks of real prompts before shipping. More than a handful of fires that are not the case it was built for means the patterns are too wide.
6. Ship it as a canary with a `review_by` date, and read its fire and heed rows at that review.

Candidate signals for later, each needing its own miss first: "remember this" to memory, "from now on" to a rule or a hook.

## Retiring or muting

- Remove the entry to retire a signal; the fire log keeps its history.
- `touch ~/.claude/.no-owner-signals` mutes every signal on this machine until the file is removed.

## Siblings

Other hinters match the owner's words too, each for one purpose with its own phrase list: `01-glossary.sh` (the owner's shorthand), `35-correction-loop.sh` (repeated corrections), `36-repeated-ask.sh`, `38-intake.sh` (document and "make it better" asks). The glossary is also data-driven. A new hint whose job is "the owner said X, so record Y" belongs in this table, not in a new hinter script.

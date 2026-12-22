---
name: daily-run
brief: "The one manager that runs the gcc's daily jobs in order, tells the owner the result, and holds model work near the usage limit"
triggers:
  - tool:gcc-daily
  - topic:daily-run
  - topic:scheduled-jobs
  - phrase:"daily run"
related:
  - rules/scheduling-discipline.md
  - features/weekly-tags.md
tier: 2
category: features
updated: 2026-12-16
stale_after_days: 120
---

# The daily run

Everything the gcc does by itself each day is started by one program, one job at a time. It keeps a
record of each job, tries again what did not finish, and puts one message a day in the zterminal inbox.
The jobs stay separate programs, so any of them can still be run by hand.

```
11:00  gcc-daily          everything owed today, in the order of jobs.json
19:00  gcc-daily-second   only what the first try did not finish
Tue    gcc-tuesday        the same pass from 06:00, plus the weekly and monthly jobs and the review
```

## Commands

The program is `~/.claude/scripts/daily-run/gcc-daily`:

| Command | What it does |
|---|---|
| `status` | Today's jobs and their results |
| `run` | Does what is owed now. Safe to repeat: finished jobs are skipped |
| `snooze 5`, `snooze 2026-12-24`, `resume` | Pauses it, or ends the pause. The two backups still run |
| `set first_at 10:30` | Also `second_at`, `tuesday_at`, `usage_limit`, `triage_cap` |
| `on`, `off` | Switches over from the old separate jobs, or puts them back. Nothing is deleted |

The owner changes the same settings in the i-dream widget, under Settings.

## Adding a job

Add a row to `~/.claude/scripts/daily-run/jobs.json`, in the place it should run. Do not give it its own
schedule.

| Field | Meaning |
|---|---|
| `name`, `says` | The id, and the words the owner reads |
| `when` | `daily`, `tuesday` or `first-tuesday` |
| `run`, `limit` | The command, and the seconds it may take before it is stopped |
| `needs` | Jobs that must be done first |
| `model` | True when it calls a paid model, so it waits while usage is over the limit |
| `backup` | True when it must run even while snoozed |
| `switch` | A Switchboard policy key. While it is Blocked the job is `paused`, jobs that need it still run, and it catches up at the first run after |
| `days` | The least number of days it reads. `{days}` in the command grows after a gap |
| `proof_file`, `proof_text` | What shows it really worked. Exit code 0 alone is not proof |
| `replaces` | The old scheduled jobs that `on` switches off |

A job can say how it went by writing `outcome=`, `reason=` and `detail=` lines to the file named in
`$GCC_SCHED_META`. `reason=held` means it is waiting for usage, and it is tried again later. A job that
makes many model calls asks `gcc-daily may-spend` before each one.

## When the Mac was off

Nothing wakes the Mac. A run whose time passed while it was off or asleep starts once the Mac is back, after a
30 minute wait. A message in the inbox says when it will start and how to start now or skip. Away for days,
it still runs once. A run started by hand never waits.

## Tuesday

Weekly jobs run on Tuesday and monthly ones on the first Tuesday, after that day's daily jobs. One that
misses its day stays owed until it is done. The last two steps make the owner's page:

1. i-dream writes its weekly page.
2. `tuesday-review.py` collects the week's results, and one Opus call checks every claim against the real
   files. It can only read. The program drops any question whose evidence is missing, closes backlog items
   that already shipped (up to 10, each with an undo command), and adds its questions to i-dream's page as
   W1, W2 and so on. The spending cap is $8.

The owner's answers are acted on by the next daily run: filed, closed, rejected, or left as a task for an
agent. To put something in front of the next review, queue a note (`features/weekly-tags.md`):
`bash ~/.claude/scripts/schedule/handoff.sh tag "<note>"`, with `--times N` to repeat it.

The results and the full review are in `~/.claude/state/daily-run/review/<date>/`. The reviewer's
instructions are `~/.claude/scripts/daily-run/tuesday-review-brief.md`.

The page also lists the small changes agents made to the owner's things without asking that week, each with
its undo, from `scripts/own-steps/own-steps.py`. A remark on that card becomes a task for the next session.

## How it decides

- **Done** means the proof was found for the current day. Anything else is tried again at the next slot.
- **Usage** comes from `~/.claude/widgets/.limits.json`. A reading over 30 minutes old blocks model work
  only when it is within 10 points of the limit.
- **After a gap** each job reads back to the last day it covered, and triage takes three times as many
  sessions until it has caught up.
- **i-dream's own retry** stands aside while the daily run is on, so paid work never runs twice.

## Where things are

Everything it writes is in `~/.claude/state/daily-run/`: `settings.json`, `record.json` (the latest row per
job), `history.jsonl`, `days/<date>.md` (the full list the inbox message links to) and `logs/`.

Tests: `python3 ~/.claude/scripts/daily-run/gcc-daily.test.py` and `tuesday-review.test.py` beside it.

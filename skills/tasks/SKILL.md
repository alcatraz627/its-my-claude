---
name: tasks
description: Shows where this session stands (needs the owner, now, left, done), read from the conversation by a small model. Sorts what the owner must decide next, lists every live goal with /tasks all, and reshapes goals in one line. Use for the task list, status, "what is left", "what now", "what do you need from me".
argument-hint: "[all | <plan file or project> | now | left [goal] | doing | drift | shape \"<one line>\"]"
user-invocable: true
allowed-tools: Bash, Read, Grep, Glob, Skill
---

## Pick one

| The owner typed | Do |
|---|---|
| `/tasks`, "status", "what is left", "what do you need from me" | the session picture, below |
| `/tasks all`, "every goal", "all projects" | `python3 ~/.claude/scripts/goals/views/path.py --all` |
| `/tasks now`, `left [goal]`, `doing`, `drift` | that goal view, in Goals below |
| `/tasks <plan file>` or `<project>`, "what now" on one | What needs the owner, below, on that file or project |
| `/tasks shape "…"`, "mark X done", "fold X into Y", "drop X" | Shape, below |

Show a script's output in a code fence, first in the reply, unchanged.

## The session picture

```bash
python3 ~/.claude/scripts/goals/session_status.py            # reads again only when the session moved on
python3 ~/.claude/scripts/goals/session_status.py refresh    # reads again now
```

Haiku reads what the owner typed, the latest answers and the task list, and sorts them
into NEEDS YOU, NOW, LEFT and DONE. Every line must name the task or message it came
from, and code drops a line that names nothing real or contradicts the task list. When
the model cannot be reached, it prints the task list alone and says so.

1. Run it and show it.
2. Read it against what you know. A wrong line usually means your task list is behind:
   correct the list, run `refresh`, and show that one. Never edit the output by hand.
3. Below it, write only what the owner asked that it does not answer.

The owner can keep it on screen: `/hub side tasks` shows the same picture in the side
pane and reads it again at the end of each turn while that tab is open.

## What needs the owner

Sort every open item with these tests, in order, and stop at the first that fits:

1. **Waits on other work?** It is blocked by that work, not by the owner.
2. **Already allowed** by the goal, an earlier message or a rule? Do it, do not ask.
3. **Can you find out?** Find out and decide.
4. **Would they answer "yes, obviously"?** Take it, and say so in one line.
5. **Anything left** needs their taste, their permission or a fact only they hold. That is
   the ask, and there are usually one or two.

An ask must be something they can clear today. Reply in this order, and leave out a part
that has nothing real in it:

| Part | Holds |
|---|---|
| The call | what should happen next, in one line, then at most three sentences of why |
| Asks | numbered, at most three, each with your drafted answer, so they reply `1a 2b` or `ok` |
| Taken without asking | one line for each call you made |
| Next | the steps to the next stopping point, and what is blocked on what |

More than three asks go to `/decision-wizard` as one page. When nothing needs them, say
that in one line and stop.

## Goals, across sessions and projects

A goal outlives a session. It is kept at `~/.claude/goals/by-id/<id>.json` with the
outcome, the checks the owner will make (acceptance rows), milestones and rows.
`~/.claude/scripts/goals/gs` writes it and the views read it.

```bash
V=~/.claude/scripts/goals/views
python3 $V/path.py             # every open row as one numbered list
python3 $V/now.py              # what waits on the owner, with the step for each
python3 $V/left.py --goal G    # one goal: its checks with their evidence, then open rows
python3 $V/doing.py            # running, handed over, in review
python3 $V/drift.py            # stale goals, old asks, built but not accepted
```

Every view takes `--all`, `--project <path|name>`, `--goal <id|word>`, `--detail` and
`--json`. With none, it shows this session's goal and the live goals of the current repo.
Check that the goals shown are the ones the owner meant before you send it.

A goal whose rows are all done but whose checks are unproven counts as built and still
waiting for acceptance. An agent's own task list reaches a goal only through `gs adopt`.

## Shape

The owner's one-liners are writes. Run the command, say it in one line, show the view again.

```bash
G=~/.claude/scripts/goals/gs
$G new "<outcome>" --accept "<kind>: <what the owner will check>" [--accept …] [--project a,b]
$G milestone <g> "<a state, true or false after 'Right now,'>"
$G task <g> <mN> "<subject>" [--gate "USER: …" --do "…"] [--lane L --tier T --kind K --domain D] [--blocked-by 3,4]
$G start|review|defer|ready|close <g> <id> [--by "<how it was checked>"]   ·   $G delegate <g> <id> --to <seat>
$G gate|ungate <g> <id> …   ·   $G prove <g> <aN> --by "<how>"   ·   $G met <g> --by "<how>"
$G fold <g> <mN|#N> into <mN>   ·   $G drop <g> [<mN>|<id>] --why "…"   ·   $G park|revive <g>
$G note <g> [goal|mN|id] "<handoff>"   ·   $G notes <g>        # read once, then gone
$G closure <g> <id> "<why>"                                    # the last hassle: a deploy, a migration, a review
$G adopt <g> <mN> --session <sid8> [ids]   ·   $G import-callouts <g> [--surface s]   ·   $G link <g>
```

- "X is done": `close` with how it was checked, or `met` for the whole goal. When a check
  is unproven, say which one.
- "Give me a goal for all this": draft the outcome and the checks from what they said they
  will look at, file it with `new`, and print the `/goal` and `gs link` lines for them to
  paste. Filing never arms a goal; only the owner does (`rules/goal-statement-on-starting-work.md`).
- "Finish the tail of #3 first" is a note on #3, never a new row.

`gs` refuses a goal with no check, a row with no milestone, an ask with no step, a subject
over 70 characters, and `met` while a row is open or a check unproven.

## A list typed by hand

It follows the same shape: the owner's items first with the step under each, one task per
row, one run of numbers through every group, no frames or emoji, parked work as a count.
`scripts/hooks/list-shape-stop.py` sends back a list of 8 or more rows with two or more of
those wrong.

## Around it

- `scripts/hooks/task-table-inject.sh` hears "what is left" and similar, and sends the
  agent to the session picture. Mute: `touch ~/.claude/.no-task-table-inject`
- `scripts/hooks/hand-rendered-tasks-stop.sh` warns on a task table typed from memory.
- `logs/tasks-render-reactions.jsonl` keeps what the owner said next, and
  `scripts/measure/reaction-join.py` counts how often that was a complaint. That is the
  measure of this skill: they should not have to ask twice.
- Tests: `scripts/goals/tests/`. Run them before changing `session_status.py`,
  `goalstore.py`, `gs`, `render.py` or a view.
- The kanban board is mothballed; `/kanban` reads it.

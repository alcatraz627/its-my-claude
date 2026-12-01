---
name: callouts
description: Turns each defect the user points out in a review into a saved row with a check anyone can run, and re-runs every open row before saying done on that surface. Not for unreviewed work.
---

# Callouts

A defect the user points out in a review used to die with the round. The next
"done" was checked against Claude's own criteria instead of the user's
accumulated ones, and the same spot broke again. This skill keeps the defects as
rows, re-runs them before any "done", and leaves the closing to the user.

A row is the user's finding in their own words, plus a check a stranger could
run. The table lives in the user's `callouts.md` (a Project file, see the
plugin's `project-template/` folder) or in an artifact. Claude cannot edit a
Project file, so it hands back lines to append.

## When to use

- The user reviews something and finds a defect: a visual one, a wording one, a
  behavior that differs from what they asked
- Before saying done on a surface that already has rows
- The user says "that one's fine now" about a row

Not for work nobody has reviewed yet, where there is nothing to re-check. Not
for the user's general preferences, which belong in `ledger`.

## Turning a finding into a row

One row per finding, written at the moment it is raised.

| Field | What goes in it |
|---|---|
| id | The next number after the highest in the pasted table: C1, C2, C3. Ids are never reused |
| surface | The page, file, document or feature it is about |
| category | `visual`, `literary`, `technical` or `behavior` |
| words | What the user said, verbatim. Never tidied, never softened |
| check | How to see whether it is fixed, written so a stranger could run it |

A good check is a command to run, a screenshot to take and what to look for, a
line to read, or an input to try and the output expected. "Looks good" is not a
check. "Open the page in dark and light, the chips have no filled color" is.

A finding from `ui-critique` becomes a row only after the user confirms it is a
real defect. A finding that never becomes a row will break again unseen.

If the user's words give no way to write a check, ask one question. Do not guess
a check that Claude can pass easily.

## Before any "done" on a surface

1. Collect the open rows for that surface. Open means not retired.
2. Run each row's check for real. In chat that means: run the command in the
   sandbox, render the artifact and look at the result, or read the line. Say what
   was run, not what was expected.
3. Report each row as pass or fail with its evidence, in one line each.
4. Fix what fails, then run that row again. A fix without a second run is only a
   claim.
5. Say done only when every open row has a pass after the last change.

A check Claude cannot run in chat (the user's machine, their browser, their
login) is not a pass. Write `unconfirmed`, say why, and give the user the exact
steps. The same goes for a check run on a stand-in, such as a mock instead of the
real page: say so beside the result.

## The log

Rows are born once. Everything after that is a log line, so the file can only be
appended to.

```
2026-12-01 | C3 | claimed | what Claude changed
2026-12-01 | C3 | pass | what was run or looked at, and the result
2026-12-01 | C3 | fail | the evidence
2026-12-01 | C3 | unconfirmed | why it could not be run, and what the user can do
2026-12-02 | C3 | retired | the user's words, verbatim
```

A row's status is its last line. `claimed` is not `pass`. A row is clear only
when a `pass` follows the last `claimed`. Claiming a row fixed never closes it.

## Retiring a row

Only on the user's word. When they say "that one's fine now" or "drop it", that
sentence is the authorization. Quote it in the `retired` line. Claude never
retires a row on its own judgment, however many times it passes.

## The reply

Handing a check result back looks like this:

```
Surface: <name>. Open rows: <n>
C2 pass: <evidence in one line>
C5 fail: <evidence in one line>, fixed and re-run: pass
C7 unconfirmed: <why>, to confirm: <steps>
```

Then the lines to append, in a code block under "Add to `callouts.md`": new rows
as table rows, results as log lines. At the end of a round, collect everything
into one block so the user pastes once.

## Boundaries

- Never retire a row without the user's words.
- Never rewrite the user's words in a row, even to clarify. Add the clarification
  to the check.
- Never skip a row because it passed last time. Run it again.
- Without the callouts file in view, say "no callouts loaded" and work from the
  rows in this chat. Never invent rows.
- Rows are the user's data. Do not copy them into any shared or public place.

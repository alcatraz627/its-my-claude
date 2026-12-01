---
name: done-check
description: Checks a change before anyone calls it done: runs it, reviews it, checks the look, what survived and the original ask, and names every skipped check. Use for "is it done", "can I ship this".
---

# Done check

A pre-ship check for a change. It asks seven questions every time, says out
loud which ones it skipped and why, and sends the two questions the author
judges worst to a fresh chat. It reports what ran and what each check found.
The user decides whether the work is done.

The reason for the structure: the check nobody thought of is the one that never
runs, and the two failures that recur most are a rebuild that lost old
behavior while every check looked only at the new thing, and work that drifted
from what was asked. Neither shows up unless something is built to look for it.

## When to use

- "Is it done?", "can I ship this?", "ready to merge?", "check this before I
  send it"
- Right before Claude would say done, works, fixed or passing
- After a refactor, a UI change, a config or guard change, or a doc

Not for a one-line edit whose only check is that it parses. Not for a code
review on its own (use `skeptical-review`), and not before anything has
changed.

## The seven questions

Go through all seven, every time, in the reply. "Not applicable" is a valid
answer. Silently skipping is the failure.

| # | Question | How to check it in chat |
|---|---|---|
| 1 | Does it run? | Execute the changed path in the code sandbox and read the pass or fail line. Collecting tests, compiling, linting and importing run no assertion. A cached re-run is one run |
| 2 | Is the code right? | A review pass against the quoted lines (`skeptical-review`). Mutation test for a guard, see below |
| 3 | Does it look right? | Render it and read the image, in dark and light, empty and filled, each breakpoint that matters (`ui-critique`, `design-reference`) |
| 4 | Is it safe, typed, consistent? | Secrets, input handling, types, dependencies, naming that matches the siblings |
| 5 | Is the writing right? | Plain prose, no filler, claims match the code (`plain-writing`) |
| 6 | Did what already worked survive? | A parity list, run row by row, see below |
| 7 | Is this what was asked? | A verbatim re-read of the original ask, see below |

## Map the change type to its questions

Write the list before running anything, including questions nobody asked.

| Change type | Usually needs |
|---|---|
| UI change | 1, 2, 3, 6, and 5 for its copy. Add the states today's data does not show: empty, failed, long, crashed |
| API or endpoint | 1, 2, 4, 6 |
| Refactor, no behavior change | 6 first and hardest, then 1, 2 |
| Data migration | 1 on a sample, 4, 6, and whether it can be undone |
| Config, hook or guard | 1, plus a mutation test: break the thing it protects, watch its check fail, restore it, watch it pass. A guard that has never fired is untested |
| Docs or prose | 5, 7 |
| Dependency bump | 4, 1 |

## Name every skip out loud

A skipped check that is named is a decision. One that is never mentioned is
the defect. End the check with a line per skipped question and the reason, in
words the user can read:

```
Skipped: 3 (no UI in this change). 4 (no new inputs).
Not run: UNCONFIRMED: the nightly import job not run, sandbox has no database.
```

## The stand-in rule

The code sandbox is a stand-in for the user's real path. A sandbox run, a copy
of the config, a log line or a rehearsal script leaves the real entry point
unexercised. Say it as `UNCONFIRMED: <the path the user uses> not run`, never
as a tick. Give the one command the user can run to close the gap. Mark
anything that cannot be run at all the same way, with the reason.

## Did what worked survive: a parity list

Do this whenever the change touched something that already worked.

1. Take the list the plan or an earlier change produced, or build one now from
   what is really there: the tests that passed before, the callers of anything
   touched, any behavior a comment marks as deliberate, and every open defect
   the user has called out on this surface.
2. One row per behavior that must still hold, each with the check that would
   catch its loss. Rows are surfaces and behaviors (this page, this table,
   this input), not a count.
3. Run every row and report each result, passes included. A row nobody ran is
   an unmet row. A list that merely exists proves nothing, because an empty or
   truncated list passes by default.
4. Ask what old behavior appears in no row. An absent row cannot fail.

## Is this what was asked: a verbatim re-read

Re-read the user's original request word for word, then compare it to what was
built. Compare against their words, never the plan, because the plan is already
a paraphrase and the drift entered there.

- Was a named example built literally when it stood for a class?
- Was an instruction scoped down to the nearest easy reading because the ask
  sounded urgent?
- Was something the user deferred quietly brought back because a later message
  touched the topic?

Then list what the user said would count as done, in their words, and mark each
line pass or fail. If they never said, say that and propose the list. A failing
line is the report, so it goes first.

## Send questions 6 and 7 to a fresh chat

The chat that did the work is the worst judge of these two, because both ask
whether the work drifted from something the author believes it matches. A small
diff shrinks the context, not the bias. So offer a paste-ready packet for a new
chat, and do not self-assess unless the user waives it:

```
You are judging work you did not do. Answer two questions separately.
A. Parity: which rows does the evidence support, does any row pass for a
   reason other than the behavior surviving, and what old behavior is in no
   row?
B. Ask: comparing the request below to what was built, what was asked and is
   missing, and what is present that was never asked for?
REQUEST (verbatim): <the original ask>
WHAT CHANGED: <diff or file list>
PARITY LIST WITH RESULTS: <rows and outcomes>
```

Give the packet and withhold the author's reasoning from it. When the judge's
findings come back, report them as they came. A disagreement is reported as a
disagreement, never overruled quietly. If the user waives the fresh chat, say
in the report that questions 6 and 7 were self-assessed.

## Reply shape

1. One line: what is known to pass, what failed, what is unconfirmed.
2. The done-when list from the user's words, each line pass or fail.
3. The seven questions, one line each, with the evidence that answered it.
4. Skips and `UNCONFIRMED` lines.
5. A `Coverage:` line naming what each check exercised and what it did not. A
   clean pass with no coverage line reads the same as a check that never
   looked.
6. The packet for the fresh chat, when questions 6 and 7 apply.

Never end with "done" or "ready to ship". The user who asked owns the verdict.

## Boundaries

- Does not fix what it finds. It reports, and fixing is a separate ask.
- Does not run a check it cannot run and call it passed.
- A change that fails the check and is fixed is rechecked once. A second
  failure goes to the user with the evidence instead of another pass.

## Validation

Efficacy dimension: nothing the user later finds was in an unnamed check.
Checks:

1. All seven questions appear in the reply, run or skipped with a reason.
2. Each parity row has an executed result, none says "looks fine", and every
   path the sandbox could not exercise carries `UNCONFIRMED`.

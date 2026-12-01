# Validation: how to tell whether a skill works

Every skill ends with a `## Validation` section. Without one the skill cannot be
measured, and nobody can tell whether a change made it better. A rubric names the
one thing the skill is judged on and two or three checks someone could run. It is
not a list of worked examples and not a score.

## What goes in the section

1. **The efficacy dimension.** What this skill is for, said as an outcome ("the
   right instrument is chosen", "findings that get acted on"), not an activity
   ("it runs").
2. **Two or three checks.** For each: what to look at, how, and what a pass is.
   Each must be runnable with what the skill's own user has. In chat that means a
   re-read of the output, a recompute by hand, a fresh-chat test, or a count over
   pasted history.

If a check names evidence that nothing records (a verdict the user never gave, a
log that does not exist), it is unrunnable. Say so and propose how to record the
evidence. Do not call it a pass.

## Dimension by skill class

| Class (examples) | Efficacy dimension | Kind of check |
|---|---|---|
| Retention (a hand-off or resume skill) | Context and attention survive a new chat | What a resumed chat gets wrong without the artifact, against with it |
| Writing (a doc, deck or PR text skill) | Prose and structure of the output | The reader's first read, the prose checks, rework the user asked for |
| Review and debugging (a code review or UI critique skill) | Useful-to-noise ratio of findings | Findings acted on, against findings reported, over the last few runs |
| Routing (a skill that picks another skill) | The right instrument is chosen | Whether the routed-to skill's result was kept, and the trigger test |
| Generation (a skill that scaffolds or writes new files) | Output accepted without rework | Whether the first draft was used, and how many corrections followed |
| Driving (a skill that runs a multi-step job) | The work finishes without the user chasing it | Nudges the user had to send, the same mistake repeated across runs |
| Measurement (a skill that computes a number) | The number is right and can be interpreted | A known case recomputed by hand |

Pick the closest class, and say plainly when none fits. Write the rubric for this
skill, not a generic score.

## Mining what the user already said (improving a skill)

Chat has no run ledger, but the user's own words in the conversation work the
same way.

- **Repeated residue.** Write down each distinct defect the user names ("it
  skipped the dry run", "it ignored my format"). A defect named three or more
  separate times is residue. Count separate occasions, not lines. Residue is a
  missing or wrong instruction until shown otherwise, and it outranks any style
  finding in the change list.
- **Do not trust self-graded outcomes.** If the skill tells Claude to declare
  "done" or "accepted" at its own finish, that verdict is the skill grading
  itself and the user never weighed in. The user's corrections, a rework request,
  a discarded result and their own words are the evidence. With none, the reading
  is "unmeasured", never "healthy".
- **No history is a finding.** If there is nothing to mine, say so, and propose
  what the skill should ask the user at its end so the next review has evidence.

## The trigger test

Write six to ten requests, half that should load the skill and half that should
go to a neighbour. Read the descriptions side by side and say which skill each
request would reach. A miss shows what the description must say or stop saying.
In claude.ai the real test is the user trying the requests in a fresh chat, so
call the result `UNCONFIRMED` until they have.

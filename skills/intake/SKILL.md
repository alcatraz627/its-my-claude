---
name: intake
description: Models a request before work starts, restating it as goal, scope ceiling, register, and what the wording exemplifies versus specifies, with one line back when readings diverge. Use before non-trivial work, when a request names one instance of a possible class, or when the last answer missed.
allowed-tools: Read, Grep, Glob, Bash
user-invocable: true
argument-hint: "[the request, or nothing to take the last owner message]"
metadata:
  maturity: prototype
---

## Brief

The pause before work that stops the right work landing on the wrong target. The
checks live in `~/.claude/skills/shared/intake.md`, which every skill reads, so this
door and the skills never disagree. Use it when no skill is running yet, or when the
last answer missed. Most runs end in six lines and no question.

## Step 0

Read `~/.claude/skills/GUIDELINES.md`, `~/.claude/skills/shared/intake.md`, and the
`## intake:` entries in `~/.claude/skills/runtime-notes.md`. The shapes a misread
takes are in `~/.claude/rules/literal-request-over-intent.md`; scan the tells.

## Run it

1. Pick the guide for the kind of work: `queue`, `change`, `screen`, `review`,
   `question` or `writing`. None fits: the five default checks alone are enough.
2. Run the checks in order and write the `INTAKE` block.
3. If check 1 named a better skill, start it with the block. Otherwise start the work,
   in the same turn.

When the last answer missed, say first which line of the block it got wrong.

## When a seat is worth it

For a large or hard-to-reverse piece of work, dispatch one fresh seat (sonnet, low,
read-only, no sub-agents, writes its verdict to a file before returning) with the
owner's verbatim words and your four answers, asking only: which answer misreads
the words? Use `bash ~/.claude/scripts/seat/seat.sh prompt --role intent-review ...`
to build the dispatch. Most runs do not need it.

## Boundaries

Never widen scope because the goal reading is generous. Never ask the owner a
question the transcript already answers. Never run this on trivial requests; a
rename does not need an intake.

## Validation

Efficacy dimension: the literal-request and dense-briefing recurrence bends.
Checks: (1) atone recurrence of `literal-request-over-intent` and
`dense-briefing-instead-of-a-direct-answer` in months with regular /intake use vs
months before (`bash ~/.claude/scripts/atone.sh search <slug>`); (2) sampled runs
show the six-line form, not an essay; (3) divergence lines that the owner answers
with "the other reading" count as catches, and there are some, because a prototype
that never catches anything is decoration.

Maturity bar: the `maturity: prototype` flag flips to stable when check (3) shows
at least one real catch across five or more recorded runs. Not before, and never
by a maturation pass alone; the flag is a claim about evidence, not effort.

## Runtime notes and ledger

Prepend a `## intake:` entry via
`bash ~/.claude/skills/shared/prepend-runtime-note.sh intake <entry.md>` when a run
taught something. Then
`bash ~/.claude/scripts/skill-log.sh record intake --task "<gist>" --outcome unknown --corrections 0 --note "divergence=<none|caught|missed> lines=<n>"`.

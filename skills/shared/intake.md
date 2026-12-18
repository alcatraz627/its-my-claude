---
brief: The intake every skill runs before its first real step. Five default checks, a guide per kind of work, and one block that travels with the work so a chain of skills asks once.
reader: an agent starting a skill
updated: 2026-12-19
---

# The shared intake

A skill runs this before its first real step. It costs a minute or two, and it exists because most rework here starts with the right work on the wrong target.

**Skip it** for a one-step ask, or when an `INTAKE` block for the same ask is already in the conversation. Then carry that block on and check only what changed.

## The five default checks

1. **Right skill?** Say the shape of the work in one line. If another skill fits better, switch to it now and take the block along. If the work has several shapes, name the chain, such as plan, then build, then `/validate`. Search with `rg -i "<word>" ~/.claude/skills/00-index.md`; use `/pick-skill` only when that finds nothing.
2. **What did they mean?** Four answers, one line each:
   - **Goal:** what is different for the owner when this is done. A complaint asks for a cause and a fix, not a menu.
   - **Example or exact:** does each named thing stand for a class? Name the class. "Exactly this", or the same words again after pushback, means exact.
   - **Limit:** what the ask does not cover.
   - **Shape of the answer:** one line, a table, a built thing, a document.
3. **Does the premise hold?** Name the one claim the whole job rests on ("this is slow because of X", "there is no tool for this") and check it with one read or one command. If it is false, say so with the evidence before building on it.
4. **Would cheap context change the plan?** Look only when the answer could change what you build, and stop at the first that settles it:
   - A search of this machine: proposals, reports, past sessions, existing scripts. Free, and it finds half-built work often.
   - One web search, for a fact that moves: a version, a price, a limit, a vendor's behaviour.
   - One scout: a single Sonnet agent, read-only, under $4, for a question that needs many files read. Its prompt follows `rules/subagent-dispatch-prompt.md`.
   A look that finds nothing is a fine result. Do not follow it with a second.
5. **Ask, or assume out loud?** Ask only when two readings lead to different work and nothing on this machine decides between them. One question, with the reading you will take if there is no reply. Otherwise write the assumption in the block and go.

## The block

Write it once, in at most six lines, and start work in the same turn.

```
INTAKE
goal     <what changes for the owner>
means    <the class or the exact thing> · not <the limit>
premise  <the claim it rests on>: <holds, or what is true instead> (<file:line or command>)
found    <what the cheap look changed, or "nothing that changes the plan">
by       <skill or chain>
assumed  <what you took as given; leave the line out when there is nothing>
```

When one skill hands to another, the block goes with it, with the owner's words quoted. The next skill reads it and does not ask again.

## Guides

A skill names its guide on its `Intake:` line. The guide adds to the five checks. It never replaces them.

### queue

Many asks in one message, several checkpoints, or "do the rest".

- List every ask with the owner's own words beside it. Merge the ones that are the same.
- For each, look for what exists first: built, half built or missing, and the file that shows it.
- Write what you would look at to call the row done, not which test passes.
- Write how the row could pass its test and still be wrong, and the check that catches it. "None beyond its test" is a valid answer.
- Size it: do it now, build it with `/bloop`, or plan it first with `/plan`.
- Set aside what only the owner can decide, each with a drafted answer, for one page at the end.
- Stop at 15 minutes or 30 rows. Start working, and add the rest as you go.

### change

Code, a script, a hook, a pipeline, a refactor.

- Find the nearest existing answer to the same question and read it before planning.
- List what must survive the change, and the check that would notice its loss.
- Reproduce a bug before explaining it. If you cannot, the job is `/probe`.

### screen

A page, a panel, a terminal screen, a picture of one.

- Read what the owner already rejected on this surface, and what was promised about it.
- Say what a first-time reader must manage in ten seconds.
- List the states today's data does not show: empty, failed, busy, too long.

### review

Judging work, your own or another's.

- Read the original ask before the diff. The first question is whether it was the right thing.
- Name what "done" was claimed on, and run that.
- Say what this review will not cover.

### question

Research, an analysis, a decision, "is this worth it".

- Write the decision the answer feeds. If no answer could change it, say so and stop.
- Say what would count as proof either way before you look.
- Check whether it was answered here before: `rg -il "<topic>" ~/.claude/assets/reports`.

### writing

A doc, a report, a pull request text, a message.

- Name the reader in one word, and what they do after reading.
- Find the facts first. A sentence without a source is a question to settle or cut.
- Check whether a document already holds this, and change that one.

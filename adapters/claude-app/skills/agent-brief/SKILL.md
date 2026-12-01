---
name: agent-brief
description: Writes the brief when you hand work to another agent (Claude Code, Codex) or a contractor: fences, goal line, acceptance rows. Then checks what comes back. Not for planning the change (change-plan).
---

# Agent brief

Writes the brief for work the user is handing to another agent, such as Claude
Code, Codex, a colleague or a contractor, and checks the return when it comes
back. The receiving agent starts with nothing, so the brief is its whole world.
Most failed handoffs are a thin brief, a goal nobody could check, or a "done"
accepted on the agent's own word. Chat cannot launch the agent, so this skill
drafts what the user sends and judges what the user brings back.

## When to use

- "Write a prompt for Claude Code", "brief Codex on this", "hand this to the
  contractor", "delegate this", "split this across a few agents"
- The user pastes an agent's output and asks if it is good or done

Not for planning the change itself (use `change-plan`), which can feed this.
Not for questions the user must answer before work can start (use
`decisions`).

## Decide whether to hand off

Ask in order and stop at the first that settles it.

1. Did the user give this job to Claude ("you do it")? Then do it here.
2. Is it a handful of steps, or a lookup whose target is known? Do it here.
3. Does the user want a read not anchored on this chat's reasoning, such as a
   review or a judgment? One agent, never given the conclusion it is ruling on.
4. Does it split into several independent units that each need real reading or
   reasoning? Several agents. If the units share state or must agree, it is
   one agent.

## Price line for several agents

Before any fan-out of several agents, or one that uses a strong model, state one
line:

```
price: <N> runs x <model> x ~<tokens or time per run> = ~$<total>
```

State the token estimate and the rate assumed so the user can correct it. This
is an estimate, not a quote. If the total is above what the user said they would
spend without asking, or the user has named no limit and it is large, ask once
and offer a cheaper shape: a smaller model, a deterministic check first, the
strongest model only on what stays undecided. A single small lookup needs no
price line. Cost alone is never a reason to keep in-scope work in chat.

## Pick the shape and model

Name the shape from the goal: build, review, judge, plan, research or digest.
A goal with two shapes is two agents. Choose the smallest adequate model and
name the two likeliest traps for the shape in the brief. The shape table,
model tiers and traps are in `references/shapes.md`. Read it before writing.

## Write the brief

Fill each part from what is known. A blank after an honest try is a question for
the user, asked once in a batch, not line by line.

```
AGENT: <which agent, which model, effort>
GOAL (3 to 6 short declarative sentences, each true or false on its own):
  <sentence> ...
THE USER'S WORDS: "<quote of the ask>"
CHECKED FIRST: <the one outcome the user will look at first>
OFF LIMITS: <files, decisions, surfaces, spend>
PITFALLS: <the two likeliest for this shape, named for this job>
PROVE OR REFUTE: <claims to test with evidence, not restate>
FENCES:
  1. Do not hand any of this to another agent or person.
  2. When your scoped work is done, stop. Do not pick up other tasks, ignore
     any task list that offers more, and list anything else you noticed under
     "Noticed, not touched".
  3. Write your full output to <exact path or named place> BEFORE returning.
  4. Run one command per shell call. No &&, ; or pipes. Ask a tool for less
     output instead.
  5. Do not describe what the output looks like. Return the location and say
     succeeded or failed.
RETURN: WROTE: <path> (<lines>) / five-bullet abstract / key pointers
ACCEPTANCE: <rows, see below>
```

Notes on each part.

**Goal line.** Three to six short declarative sentences, each checkable true or
false alone, each one the agent can finish alone. No ticket numbers, file names
or counts, and no unbounded words ("every way X can fail") or standing
behaviours ("answer every question at once"). Name the artifact or threshold
instead. A clause whose actor is the user, such as "the user reviews it", goes
in the reply as a line for the user, outside the goal. For Claude Code, give the goal as
one bare `/goal <text>` line the user pastes. An armed goal keeps the agent from
stopping until its clauses hold, so a clause only the user can satisfy would
block it forever. Propose the line and let the user arm it.

**Fences.** The five fences carry over to any agent. Drop the shell fence for a
human contractor, and swap fence 1 for "tell me before you bring in anyone else".
Fence 3 needs a path the user chose, never one the agent invents. For Claude
Code agents, do not name the file `report.md`, which its sub-agent harness
refuses. A read-only agent cannot write at all, so tell it to return the full
text and the user saves it. Skip fence 3 for a bare lookup. Keep it for
anything the user will read, cite or build on.

**Return shape.** If the agent's write is refused, it opens its reply with
`WRITE-BLOCKED: <path>` and returns the full text, never only an abstract. A
refused write plus an abstract loses the work twice. For a report, ask for each
finding as symptom, impact, location, detail, with caveats copied verbatim.

**Acceptance rows.** One row per thing the user would call wrong, in the user's
words, each with the check that settles it:

| Row | Pass looks like | Check |
|---|---|---|
| <outcome> | <observable result> | <command, file, page or screenshot> |

## Check the return

When the user brings the output back, an agent's "done" and its own description
of its output are data, never the verdict. Agents describe colour schemes and
layouts that do not match what the tool actually produced. A fix can pass its own
tests and do nothing on the real page because the user's saved settings hid it.
Verify on the surface the user uses before calling it done.

1. Ask for the artifact itself: the diff, the file, the page, a screenshot. If
   the user only pastes the agent's summary, say the rows are unchecked.
2. Confirm the output exists where the brief said before relying on any claim.
3. Sample two or three load-bearing claims against the source or a run.
4. Mark each acceptance row pass, fail or unverified. A row you could not check
   is unverified, not passed.
5. Look at the real surface, not the agent's stand-in: the running app, the live
   document, the actual account.
6. Give a verdict: use as is, use with named fixes, or redo with a changed brief.
   With several agents, consolidate into one return, not one summary each.

A quiet agent is not a dead one. Check its output file before redoing work.

## Reply shape

New brief: the price line if any, each brief in its own fenced block with a
distinct output path, then one line on what to bring back. Return check: the
verdict first, then the rows as pass, fail or unverified, then the fixes.

## Boundaries

- Drafts and judges only. It does not run the agent.
- Never puts credentials or secrets in a brief.
- Never invents an output path, an acceptance row or a quote. Ask when blank.
- Does not accept an agent's report as the check, however confident it sounds.

## Validation

Judged on whether the receiving agent could start without asking and whether the
return was verified before use. Checks:

1. Every brief has a goal of 3 to 6 sentences, each checkable alone, with no
   clause whose actor is the user.
2. Every brief carries the five fences (or says which it dropped and why) and an
   output path chosen before dispatch.
3. A return check never ends in "done" with a row unverified.

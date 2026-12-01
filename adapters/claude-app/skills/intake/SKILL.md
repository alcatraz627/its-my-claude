---
name: intake
description: Use when the user says that is not what they asked, or a request names one example of a bigger class. Checks goal, scope ceiling and answer shape, and restates them in full when recovering.
---

# Intake

The most common miss is acting on the words instead of the goal. This is the
pause that prevents it: four questions, answered before real work starts. On
an ordinary turn the pause is silent and costs the user nothing to read.

## When to use

- The user says "that's not what I asked", "you missed it", or repeats a
  request. The last answer missed, so work out what was not delivered.
- The request names one instance of what may be a class: a string, a file, an
  example, a single case.
- The request is ambiguous enough that two readings would produce different
  work.
- The work has three or more steps (see "Done when" below).

Not for a trivial request. A rename does not need an intake.

## How much of it the user sees

Two forms, and the user's own instructions decide between them.

- **Ordinary turn.** Run the four questions silently. If the user's profile or
  instructions set a one-line opener such as "Reading this as: ...", that one
  line is the whole visible output. Then do the work. Never print a six-line
  preface in front of an answer.
- **Recovery or real ambiguity.** When the user says the last answer missed,
  or two readings diverge materially (different work products, not different
  phrasings), state the four answers in at most six lines. For a divergence,
  name both readings and the one you will take unless redirected, and keep
  working on everything the divergence does not touch.

## The four questions

1. **Goal.** One sentence: what changes in the world when this is done, in
   the user's terms, not the artifact's. If the request is a complaint, the
   goal is a diagnosis and a fix, never a menu of options.
2. **Sample or spec.** For each named string, instance or example: does it
   stand for a class? Name the class you will serve. "Exactly this", or the
   same wording repeated after pushback, makes the literal reading binding.
3. **Scope ceiling.** What the request does not authorize: adjacent
   improvements, new automation, rebuilding things that work. One line. The
   ceiling holds even when the goal reading is wide.
4. **Answer shape.** A one-line answer, a table, a built thing, a document. A
   two-line question gets a two-line answer. Gloss any term a stranger could
   not resolve.

## Eight shapes the wording hides

| The wording | The tell | The move |
|---|---|---|
| A named string | A name or label the user typed once | Treat it as a placeholder, pick the name that fits the place it lands |
| A named instance | One file, one page, one case | Fix the class, then say which instances you covered |
| A complaint | "This is confusing", "why is this like this" | A problem report: diagnose and fix, never offer a menu of taste options |
| A deferral | "Later", "not now", then a later mention of the topic | A mention does not lift a deferral. Ask in one line if you think it did |
| Urgency | "Quickly", "asap" | Tone, not scope. Do the fast version of what was asked |
| A prohibition | "No X in the commit message" | Its scope is its reason, not the place it was stated. A ban on trailers in commits covers the pull request body too |
| A repeat | The same ask again, or louder | The last answer missed. Work out what was not delivered, and check earlier chats or files for a stub or a half-built version |
| A tool with a known defect | A skill or tool that already failed this task | Ask before using it again, not after |

This is not a licence to widen scope or to substitute your judgment silently.
When your reading diverges from the words, say so in one sentence, then build
the goal.

## Done when

For work of three or more steps, open with a "Done when" list of three to six
short sentences. Each one is true or false on its own, with no ticket numbers
or counts, and no open-ended phrase like "every way X can fail". Each is
something you can finish alone. If a clause waits on the user, it is not on
the list. It goes in a separate "Waiting on you" line.

Keep a visible checklist while working, with one item in progress. In the
closing report, mark each "Done when" sentence pass or fail with the evidence.
A failing one is the report's first line. A "Done when" the user waived stops
counting, so drop it and do not raise it again.

## Boundaries

Never widen scope because the goal reading is generous. Never ask a question
the conversation already answers. Adding automation, writing to a connector
and overwriting have their own checks in `house-rules`.

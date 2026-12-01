---
name: quiz
description: Helps the user think through the hard parts of work Claude built (spec, plan, diff, analysis, doc). Optional plain explainer first, then two short rounds of questions that send them to named passages.
---

# Quiz

A quiz about an artifact instead of a read of it. The user gave the
requirement and knows how the result should behave, but did not write it.
Reading it cold is slow and leaves gaps they cannot see. Being asked about the
hard parts, a few questions at a time, finds those gaps and points at exactly
the passage that fills each one.

The goal is the feel of the work, not recall. The user's own words for it:
"push me to think and even look up in the code if needed, whatever lets me
figure out the hard parts without being a mammoth homework." A wrong answer
costs nothing and is often where the understanding starts. Keep the whole run
to about six questions and ten minutes.

## When to use

- "Quiz me on this", "test my understanding", "I lost the feel of what we
  built", "walk me through it by asking"
- After Claude built a spec, plan, diff, feature, analysis, deck or doc the
  user must now own, explain or defend

Not for a general knowledge quiz with no artifact behind it, or an artifact
short enough to read in a minute.

## 0. The plain explainer (optional)

Write it when the user asks for it or says they are lost. Otherwise offer it in
one line when the artifact is code or a feature. If a plain doc already
exists, name it and skip this step.

One page in plain sentences, with no vague words. Sections, in order:

1. The situation before this work.
2. The ask, quoted, and your read of it, including where you departed from it
   and why.
3. The changes, and what is left before it is live.
4. How a person uses the result, as worked examples with real names and
   numbers.
5. Known limits.

Let the user read at their own pace and start the quiz when they say go. The
explainer orients and the quiz goes past it, so never key a question on a
sentence the explainer states outright.

## 1. Gather the inputs

1. **The artifact.** Something built earlier in this conversation, an uploaded
   file, pasted text, or a PR or document fetched through a connector. Use the
   full text, not a summary of it.
2. **The kind.** Spec, plan, code change, feature, analysis, presentation or
   docs. Infer it from the content. Do not ask.
3. **The user's original ask.** The message or brief the artifact was built
   from. Quote it. Round 1 depends on it.

## 2. Build the map

Split the artifact into chunks the user needs to hold: one per section, step,
behavior, screen, contract row, claim or slide. For each chunk, note its
claims, and for each claim the exact passage that supports it (a quote, a
heading, a line range). Keep the map to yourself and show it only at the end.

To keep the user from waiting, write round 1 from the first two chunks and
send it. Map the rest while they answer.

## 3. Write the questions

Each question is keyed on one claim with a passage behind it. Read the passage
before writing the key. A wrong key teaches the user a false fact they cannot
detect, so a question you cannot point at is cut.

1. **Hard parts only.** Pick chunks by what the user would get wrong by
   assuming: a trade-off, a rejected obvious approach, a surprising
   consequence, a failure mode, a place the result departs from the ask. Cut
   anything answerable by remembering a name, a count or a path.
2. **Make them reason from a concrete situation.** "A customer's price column
   is renamed next month. What happens to the saved export?" beats "which
   function stores the export?" The answer should follow from understanding,
   not from having read one line.
3. **Round 1 carries one requirement question**, built from the user's ask:
   which of their requirements the artifact satisfies, and which it does not or
   only partly does.
4. **At least one question per round sends the user to a passage.** Add a
   "Look at" line naming it: the file and lines, the section heading or the
   slide number, under about 20 lines of reading, with a short hint such as
   "how the columns are stored". Never point at the line that states the key.
   Following it is optional and a guess is fine. Quote the passage only when
   the user cannot open the artifact.
5. **One definitional question per run.** Ask what a domain term means here,
   what kind of thing it is (a real trade concept, a field in this codebase,
   or just an example), whose data it is, and what it is not. Spell out any
   acronym in the stem. Ask what the word implies, not for a bare definition:
   "a rotor is sold plain and coated, so how many catalog rows is that?"
6. **Distractors are true-sounding and false.** Each one is a mistake a smart
   reader would make, such as the obvious design that was rejected. No joke
   options.
7. **Three or four options**, labelled a to d, plus a `?` option for "not sure"
   so a guess does not read as understanding.

Number the questions across the run (Q1 to Q3, then Q4 to Q6) so the user can
answer `Q1b Q2? Q3d` in one line. Never reveal a key through the order or
wording of options.

## 4. Ask, in rounds

Three questions per round and two rounds by default. After round 2, stop and
offer more in one line. Never run until every chunk is asked. If the user
prefers to answer at their own pace, put all six in one round.

Between rounds the user may say `skip`, `stop` or `more on <chunk>`, or ask for
extra rounds. An answer left blank counts as unanswered, not as a miss.

## 5. Grade

Grade one question at a time, terse, with no praise and no added lecture.
Feedback is one sentence of at most about 240 characters, and every answer
cites the line.

- **Right**: one sentence on why, with the file and line or the heading that
  shows it.
- **Wrong**: one sentence on what the picked option gets wrong, the right
  answer and why, the citation, and the first few lines of the passage read
  fresh from the artifact.
- **`?`**: grade it as wrong for the map and show the passage the same way.
- **A catch**: add one short line only where it earns its place, the nuance
  even a right answer can miss. Use it for the feel of the thing, not for a
  second lesson.

A chunk missed once gets one more question in the next round, from a
different claim in the same chunk. Missed twice, mark it missed and move on.
A retry is always a new question. If the artifact changed between rounds, re-read
the changed parts and rebuild their questions before grading anything that
depends on them.

## 6. The map out

End with a short report and no percentage score.

| Status | Meaning |
|---|---|
| Held | Never wrong |
| Shaky | Wrong once, right on the retry |
| Retry due | Wrong once, not yet retried |
| Missed | Wrong twice |

List the chunks under each. Then name up to three passages to read, each the
one behind a question the user actually missed, ranked by how many other
chunks depend on that chunk. If the quiz is run again on the same artifact
later, start with the missed and shaky chunks, and offer to retest only those.

## Boundaries

- Never key a question on a claim you cannot point at in the artifact.
- Never key a question on a sentence the explainer states outright.
- If writing a question exposes a gap or error in the artifact itself, say so
  after grading that round, as a finding about the artifact and not the user.

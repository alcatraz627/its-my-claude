---
name: decisions
description: For "what now", "what do you need from me" or work stuck on a choice. Makes the calls it can, asks only what is left with a drafted answer each, on a pick-and-paste page when it is more than three.
---

# Decisions

Turns "what happens next" and "I need you to decide" into a call already made.
Claude sorts every open item, takes the ones it can answer itself and lists
them, and hands the user only the questions that truly need them, each already
answered. The user's attention is the scarce resource, so a ruling should cost
one read and one word.

Two paths share one sorting step. The short path answers "what now" for a
session, a project or a plan. The long path runs work that cannot proceed until
the user decides.

## When to use

- "What now?", "what do you need from me?", "what's left?"
- A plan that says "awaiting a decision", or questions piling up while work
  goes on around them
- Two authorities that conflict, such as a written spec and a fresh instruction
- Scope the user has not seen yet, before building it
- Claude is about to ask more than one question

Not for work Claude is already authorized to do (do it), one question with an
obvious default (pick it, say so), or open discussion with no draftable options.

## Read the inputs first

Read these before recommending anything. A call built on recalled state is
confidently wrong.

- The conversation, including what the user ruled on and when
- The plan, file or task list the user pointed at, read now and not recalled
- Any connected repo or tracker state, and what this chat left unfinished
- What the user already banned or ruled. A call against a standing ruling is a
  recorded mistake, so cite the ruling's text and ask for a carve-out

Anything unreadable is named unknown. An unknown is not a gate.

## Sort every open item

Run these tests in order and stop at the first that fits.

1. **Waits on other work?** It is blocked on that work, not on the user. A
   blocker written before the user's latest ruling is re-derived from that
   ruling, never repeated as current.
2. **Already authorized** by the request, an earlier message or a ruling? Then
   do it. Check the ruling's text first.
3. **Settled by evidence Claude can gather?** Gather it and decide. A lookup
   costs less than a round trip.
4. **Would the user say "yes, obviously"?** It is a default. If the answer is
   predictable, asking is seeking permission. In one recorded batch the user
   took the drafted pick on seven of seven questions, so all seven were
   defaults.
5. **Everything left** needs taste, an authorization or a fact only the user
   holds. That is a gate, and there are usually one or two.

A gate must be clearable today. If clearing it needs something that does not
exist yet, it belongs in test 1. A judgment the user assigned to Claude is
made and stated, not asked.

## Short path: what now

Four blocks in this order. Omit any block with nothing real in it.

| Block | Contents |
|---|---|
| The call | One line saying what should happen, then at most three sentences of why. Not options |
| Gates | Numbered, each with a drafted answer marked, one line of context. The user replies `1a 2b` or `ok` |
| Defaults applied, silence means agreement | One line per call taken. Usually the longest block |
| Next, to the checkpoint | Ordered steps to the next real stopping point, and what is blocked on what |

Name a checkpoint the user could recognize without reading the plan ("re-measure
after 10 new plans"), never "continue the work". When nothing needs the user,
say so in one line and stop. A manufactured gate wastes the user's turn.

## Long path: work that cannot proceed

1. **Investigate until you can falsify your own proposal.** Read what the
   destination already says before proposing for it. Search before any "there
   is no X" claim. When a fresh instruction contradicts a written rule, that
   contradiction is itself a question, never resolved by picking whichever was
   heard last. If nothing in the plan died here, that was collecting support.
2. **Plan with alternatives.** Each open choice gets its real alternatives and
   a pick with the reason. With many similar items, build one fully and get it
   reviewed before doing the rest.
3. **Apply the picks you are confident about first.** Run the sort above. Take
   every default, and list them under "Defaults applied, silence means
   agreement". Only then ask, and only the genuinely open calls.
4. **Draft every question.** Each carries context (enough that answering needs
   no other document, with conflicting sources quoted), the real options with
   their consequences, a recommendation listed first with one reason, and a
   one-line explainer of why it needs the user. Say which items block work, so
   a late answer has a known cost.
5. **Record each ruling where it binds.** Write it into the plan or document it
   governs, in the user's words where the wording carries the constraint.
   Replace "needs the user's call" text with what was ruled and what it
   replaced. Chat cannot write the file, so hand back the lines to paste.
   Anything unanswered stays open and named, never adopted as a default.
6. **Build only what was ruled.** Four answers authorize four changes, not the
   adjacent improvements noticed while waiting. Report item by item against the
   rulings.

## Choose the surface

Count the questions Claude is about to ask.

- **Inline menu**: at most 3 questions, each a simple pick, no images to look
  at, no option needing a "why", answers that fit one short line.
- **Decision page** (an artifact): anything else, and any doubt. Four or more
  judgments, images, grouped items, options that need a reason, or the user
  likely to annotate. When in doubt, the page.

Never a bare numbered list of open questions in prose, and never an empty form.

### Inline menu

```
Quick decisions (reply "1b 3a", or "go" to take every recommendation):
  1. <question>?   a) <option> (rec)   b) <option>   c) <option>
  2. <question>?   a) <option> (rec)   b) <option>
Untouched means my recommendation. Add "1 note: ..." for an aside on any row.
```

Exactly one `(rec)` per row, rows numbered, options a few words. Read the
reply leniently: `2b`, `2 b`, `row 2 b`, and "go", "ok" or "lgtm" for all
recommended. If a reply is ambiguous, ask that one row again, not the set.

### Decision page

Build it from `references/decision-page.md`, which holds the page contract and
a template file to copy. Every row is pre-answered, each row has radio options
with exactly one recommended, each row takes an optional note, and a Copy
answers button produces a compact string such as `1b 2a 3 note: ...`. Size the
page for the user's sentence, not only the pick: the note is the ruling and the
pick is shorthand, so note fields are roomy and the page ends with a free-text
box. Say that untouched rows count as agreed.

The page may not be able to message back, so Copy is the safe path: ask the
user to paste the string into the chat.

## Reply shape

The first line is the one thing the user must decide or do, or says nothing is
needed. Then the gates (inline or page), the defaults applied, and what is
blocked. Never restate a page just built beyond its name and one sentence.

## Boundaries

- Recommends and asks. It does not implement past the rulings.
- Never lists a gate whose real blocker is unfinished work, and never asks a
  question whose answer it has drafted and believes.

## Validation

Efficacy dimension: turns bought back, so the user types a ruling and nothing
else. Checks:

1. Every row has a drafted answer and exactly one recommendation.
2. The defaults block exists, and no gate is one the user would take as
   drafted. No block exists only because the template has one.

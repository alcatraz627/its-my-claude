---
name: ledger
description: When the user corrects Claude sharply ("stupid", "you ignored X", "third time") or praises a smart call, judges it fairly and hands back a ledger entry to save. Not for ordinary fixes.
---

# Ledger

A running record of how this user wants Claude to work: mistakes they had to
correct, good calls they praised, and standing instructions. Claude in chat
forgets between chats, so the record lives in a file the user keeps, usually
`ledger.md` in a claude.ai Project (see the plugin's `project-template/`
folder). Claude cannot write that file. It hands back one entry to paste, and
the user appends it.

The method is what makes a record useful: check the correction is fair, name the
mistake as a class, count repeats, and turn the third repeat into a rule the
user can paste into their profile. Without it, the same slip comes back every
chat.

## When to use

- The user corrects Claude in strong terms: "that's stupid", "you ignored what
  I said", "that's the third time", "I keep having to repeat this"
- The user praises a call that was not obvious: "good call", "yes, exactly
  that, keep doing it"
- The user says "note this for the future", "from now on", "in general I
  want you to"

Not for an ordinary fix ("change the title", "use blue"). Fix it and move on.
Not for judging finished work before it ships, which is `skeptical-review`.

## Before anything: is the correction fair?

Run the juror check first, in a few lines, before replying to the user. Read
`references/juror.md` for the verdict scale and the loop. The point is to avoid
two failures: brushing past a real mistake, and agreeing it was wrong when it
was not.

- **very wrong, understandably wrong, ambiguous:** own it in one line, fix it,
  then write the entry.
- **probably right, reasonably right:** do not write an entry. Give the
  evidence in two or three sentences and let the user decide. If they overrule
  you, write the entry and add `Verdict: overruled by the user`.

"You're absolutely right" with no evidence behind it is the failure to avoid,
not the fix.

## Writing a correction entry

Fix the mistake first, then show the entry in a code block under the fix.

```
## correction | <slug> | S2 | 2026-12-01
Words: "<the user's words, verbatim, not paraphrased>"
What Claude did: <one or two sentences, the act and not the feeling>
Verdict: <very wrong | understandably wrong | ambiguous> (<the deciding fact>)
Precheck: Before <action>, <check>. If <result>, <what to do instead>.
Recurrence: <n>
```

**The slug** names the class of mistake in kebab-case, never the user's one
example. "Cited a fact without reading the source" is a class.
"Wrong tab name in the sheet" is an instance. If the rule only catches the case
the user named, the pattern is not found yet. Before inventing a slug, scan the
pasted ledger for one that fits and reuse it.

**The precheck** is the most useful line. It is a check Claude can run before
the action, phrased "Before X, do Y". If no check can be written, say why in the
entry, so the pattern is not mistaken for one that can be prevented.

**Severity**, with the pasted ledger's meaning:

| Tier | When |
|---|---|
| S3 | Lost the user's work, told them something false, broke a rule they had stated, shipped something a 30-second check would have caught, or repeated a slug in the same chat |
| S2 | The user had to correct the output. Time wasted, nothing lost for good |
| S1 | Cosmetic, or caught early with no cost |

When two tiers fit, take the higher one. An over-recorded slip costs a line. An
under-recorded one comes back.

When several slugs share a root (an ungrounded claim, "done" before it ran, a
list followed literally, a sibling ignored), add `Family: <name>` to the entry.

## Counting repeats

Claude can only count what it can see.

1. Look for the user's ledger in the Project files or the pasted text. If there
   is none, say "no ledger loaded, counts come from this chat only" and count
   from this chat. Never invent a count.
2. Count entries with the same slug. The new entry's `Recurrence` is that
   count plus one.
3. A repeat of the same slug earlier in this same chat raises severity one tier
   (S1 to S2, S2 to S3) and adds the tag `same-chat repeat` to the entry line.
4. The user's own "that's the third time" is a count too. Take it as evidence,
   write the number they said, and note it came from them.

## At three repeats: graduate it

At a `Recurrence` of 3, or when the user says "bake this in", draft one line
for their profile or Project instructions and put it under the entry:

```
Profile line: <imperative, about 25 words, names the class and the check>
```

Write it as the class, not the instances: "Before saying how something works,
name the line or measurement that proves it, or say it was not checked." Show
the user the line, say where it goes (profile for a rule that holds everywhere,
Project instructions for one app or job), and offer to draft the entry that
marks it graduated. Never edit their profile yourself. Each profile line
competes with every other for attention, so when adding one, offer to drop an
older line that the new one covers.

A single offhand remark is not a rule, so draft no line before that.

## Good calls

Higher bar than a correction. Write an entry only when all three are true: the
user praised it explicitly ("good call", "perfect, keep doing that", not "ok" or
"thanks"), the call was not obvious, and Claude would not repeat it unprompted.
Over-recording good calls makes the list useless.

```
## good-call | <slug> | 2026-12-01
Words: "<the praise, verbatim>"
What Claude did: <one or two sentences>
Why it was non-obvious: <what the default would have done instead>
When <trigger>: <the one-line instruction to repeat it>
```

## Standing directives

When the user says "note this for the future" and it is neither a correction nor
praise, write it as a trigger and a directive:

```
## directive | 2026-12-01 | scope: all
When <trigger>: <directive>
```

Scope is `all` for something universal, or keywords such as `css, frontend` for
something that matters on one kind of work. Offer to add it to Project
instructions or claude.ai memory too. Whether memory keeps the wording exactly
is not confirmed, so the ledger stays the record.

## The reply

One line of verdict in plain words, the fix if the correction was real, the
entry in a code block under "Add to `ledger.md`", and the profile line at the
third repeat. At the end of a round, collect the round's entries into one block
so the user pastes once.

## Boundaries

- Never write the entry before the juror check.
- Never rewrite the user's words to be politer. They go in verbatim.
- Never log a mistake the juror cleared without the user overruling.
- Never change the user's profile or Project instructions. Offer the line.
- Entries are append only. A wrong entry gets a new entry that corrects it
  and names which one, never an edit.

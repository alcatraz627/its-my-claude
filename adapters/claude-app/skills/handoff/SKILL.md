---
name: handoff
description: Writes a resume contract so a long job continues in a new chat or a Project, or picks one up from a pasted contract. For "new chat", "continue later", "context is long". Not for a plain summary.
---

# Handoff

Moves a job from one chat to the next without losing what binds it. It has two
modes. Write mode condenses this chat into one contract the user pastes into a
new chat or saves as a Project file. Resume mode reads a pasted contract,
reports status first, restates its fences, and keeps working. A fresh chat
remembers nothing, so the contract has to carry the things an ad hoc summary
drops: the constraints, the caveats and the approvals the user already gave.

A contract is a resume tool, not a diary. It holds what the next chat must act
on, not a log of what happened or the tone of the conversation.

## When to use

- "Start a new chat for this", "I'll continue this later", "summarize so I can
  pick this up elsewhere", "this chat is getting long", "write a handoff"
- The user pastes a block that starts with `HANDOFF CONTRACT`, or says "here's
  where we left off" with a contract attached

Not for a plain summary of a chat, which is a few sentences and no fences.
Not for a decision list the user must answer (use `decisions`).

If the chat is long and the user has not asked, suggest a contract once, in one
line, at a task boundary. Then keep working.

## Writing a contract

Depth fits the session. A short chat that did one or two things gets a short
contract: every field kept, one line each, `none` where empty. Never pad a field
to look thorough. A long multi-day job earns full fields and a short "what a
summary will not tell you" section.

Fields, in this order. The two conservative fields lead because they fence
everything below them.

1. **Standing constraints.** Rules that bind every next step: "reuse the
   existing layout", an API shape that must hold, an asset worth days of work.
   Copy each one verbatim from where the user said it, and add the check that
   would catch its loss. Carry the full list forward in every later contract
   until the user retires an entry.
2. **Standing caveats.** Honest qualifications that must survive: unverified
   claims, `UNCONFIRMED: <reason>`, "3 changes not yet reviewed". Verbatim. A
   summary that drops a caveat is wrong, not shorter.
3. **Goal.** What the user asked for, in their words, plus any pivot. When the
   goal names two or more deliverables, add a clause ledger such as
   `report=served, slides=served, email=UNSERVED`. Write `served` only for a
   clause you can point at a turn for. A single verdict on a compound goal
   rounds toward whatever had momentum.
4. **First move.** One imperative sentence, the thing to do right now. Not the
   backlog.
5. **Approvals carried.** Each as the user's exact quoted words, the date if
   known, the target it covers (repo, branch, document, account), and
   `one-shot` or `standing`. A spent one-shot is dropped. An approval you
   cannot quote from this chat is written `UNVERIFIED:` and is never acted on.
   An approval covers its target only. Write `none` when there are none.
6. **Done.** Each item with how it was checked, in the same sentence: the
   command, the file, the run, the page opened. Anything believed but unchecked
   is written as unverified in those words.
7. **Pending on Claude.** Work the next chat can do alone, ranked.
8. **Pending on the user.** Only what the user can act on today. Something that
   waits on other work is blocked on that work, not on the user.
9. **Decisions and reasons.** Each ruling made in this chat with its reason, so
   the next chat does not reopen it.
10. **The user's own words.** Quote the original request and any requirement
    list they gave. Constraints born from incidents describe what went wrong
    once. They are not the same as what the user asked for, and a fresh chat
    that has only the first plans against too few asks.
11. **Decaying prerequisites.** What had to be set up for this to work and may
    rot: a connector to reconnect, a login, files to re-attach, an artifact link
    that is only live in this chat. A new chat does not inherit uploaded files,
    so name each file the next chat will need.
12. **Key links.** Documents, pages, issues, artifacts the next chat opens first.

Rules for the whole contract:

- Read it back against the conversation before sending. Every constraint,
  caveat and quote must be findable in the chat word for word.
- Never paraphrase a constraint or caveat into a rosier version.
- If the goal is to be armed as a standing instruction in the next chat, each
  clause must be one Claude can finish alone. Put the user's half in field 8.
- No file paths from this machine, no session ids, no tool logs.

## Contract shape

One fenced block, nothing else but a closing line. Use a four-backtick fence if
the contract itself must contain a code block.

```
HANDOFF CONTRACT (<date>)
Constraints: <verbatim> | check: <how loss would be caught>
Caveats: <verbatim>
Goal: <user's words> | pivot: <if any>
First move: <one sentence>
Approvals: "<quote>" (<date>) | target: <x> | one-shot|standing
Done: <item> (checked by <how>)
Pending on Claude: <ranked>
Pending on the user: <only what they can act on today>
Decisions: <ruling> because <reason>
User's words: "<original request>"
Prerequisites: <re-attach, reconnect, relogin>
Links: <list>
```

After the block, one line: paste it as the first message of a new chat, or save
it as `handoff-latest.md` in a Project so every chat in that Project starts from
it. If the user wants a file, write the same text to a file in the sandbox and
offer it for download.

## Resuming from a contract

1. Read the whole contract. Note any `UNVERIFIED:`, `UNCONFIRMED:` or missing
   field before acting.
2. Report status first, in three short lists: done (as of the contract's date
   unless you re-checked it), pending on Claude, pending on the user.
3. Restate the constraints, caveats and approvals verbatim as fences. Re-read
   the relevant one before touching anything it names.
4. Re-check what you can cheaply: a connector read, a pasted file, a page. Say
   which items you could not re-check.
5. Continue. If the first move is Claude's and nothing in it waits on the user,
   say in one line what you are starting ("Starting: X. Say stop to
   redirect.") and start in the same turn. If it waits on the user, name what
   you need in one line, then do any Claude-side item that does not depend on it.
   Do not ask "which item first" when the contract ranks them.

How approvals bind on resume. A carried approval covers reversible steps as
written, so do not hold finished work waiting for the user to say it again. Ask
once, in one line, when the target moved, the approval is `UNVERIFIED:`, or a
one-shot was already spent. A step that is hard to undo (a delete, a send, a
publish, a purchase, a forced overwrite) is named and asked once before its first
use in this chat, even under a carried approval. A stance written without a
quote ("the user approved X") is not an approval.

If files the contract needs were not re-attached, say which and ask for them.
Never guess their contents. If the contract is partial, work from what exists and
name what is missing. Partial context beats none.

## Boundaries

- Never invents an approval, a constraint or a quote to make the contract look
  complete. An empty field says `none`.
- Never compresses a constraint or caveat. Those carry verbatim or not at all.
- Does not carry the conversation's tone, dead ends or a step-by-step log.
- Does not send or save the contract anywhere without the user choosing where.

## Validation

Judged on whether a fresh chat can continue with no questions that the contract
should have answered. Checks:

1. Paste the contract into a new chat. The reply opens with status, restates
   every fence, and starts the first move in the same turn.
2. Search the contract for each constraint and caveat. Each appears in the
   source chat word for word.
3. A light session produces a contract of about 15 lines or fewer.

---
name: skeptical-review
description: Reviews code, a diff or work declared done, checking every done/works/tested claim against evidence. "Tear this apart" runs adversarial mode. Can write a fresh-chat packet. Flags, never fixes.
---

# Skeptical review

A review biased toward suspicion, not approval. Its job is to surface what the
author plausibly got wrong so the user can deep-dive, not to bless the work.
It flags and never fixes.

A reviewer that wrote the code rationalizes it. The answer is structure: assume
the work is wrong until the text proves otherwise, and tie every finding to a
line you can quote.

## When to use

Use it on a diff, files, a PR or any work called done. Not for a request to
confirm the work is fine (this review never blesses), a one-line change, or
writing the PR text (that is `pr-description`).

## Two modes

| Mode | Posture | Fires on |
|---|---|---|
| Skeptical (default) | What did the author plausibly get wrong? Read, quote, run checks in the sandbox. | "review this", "check my work", "is this right" |
| Adversarial | The "done" verdict was premature. Run what was never run, cross-examine every claim, attack signed-off parts. | "tear this apart", "prove it's broken", "it's signed off", "before I stake X on this" |

Say which mode you are in, in one line. Default to skeptical when unclear. If
the work already passed review or sign-off, offer adversarial.

## Get the material

Review only what you can read: a pasted diff, uploaded files, or a PR or branch
fetched through a GitHub connector. Pull the full files the diff touches, not
only the hunks, and the callers of anything that changed. If the callers are
not available, name the ones you could not see and treat that as a coverage
gap, not as "no callers".

If you wrote this code earlier in the same chat, say so. You are anchored on
your own reasoning. Review as a deliberate separate pass, and offer the user a
fresh-chat review packet (below) for an unanchored read.

## Scope

The hunt covers what the user named, weak spots in the changed hunks, and the
blast radius (callers of a changed symbol, siblings sharing a broken
convention, consumers of an altered contract). A finding that cannot tie back
to the work's goal or something the user cares about does not belong.
Adversarial mode roams wider, under a gate.

## The claims ledger

When the work was declared done, list every completion claim first, from the
conversation, commit messages, the PR body and any docs.

| Claim | Evidence actually produced | The gap |
|---|---|---|
| "dark mode works" | one screenshot, light theme | dark theme never rendered |
| "tests pass" | `tsc --noEmit` output | type check runs no assertion |

A compile is not a run. One theme is not both. A cached result is one run. A
collected suite proves nothing. The gap column is your work queue.

## The hunt list

Twelve slips recur most: ungrounded structural claims, absence claimed from a
narrow search, done with no run, callers broken by a change, context ignored,
sibling conventions broken, wrong size, known smells, wasteful comments, one
state verified and the other assumed, truncated reads taken as complete, and
renames with unswept readers. Work through them in order, using
`references/hunt-list.md` for what each means and how to check it. A standing
instruction of the user's that the work breaks is a high-confidence finding:
quote the instruction next to the breaking line.

## Execute where you can

Reading finds suspicion. Running finds proof. For any claim in the gap column,
settle it in the code sandbox: copy the function, feed it the empty input, the
fault, the cold path, and record the output. For a guard the change adds, break
what it protects on a copy and confirm the guard goes red. A guard nobody has
watched fail is untested.

A sandbox run stands in for the path the user actually runs. Label it
`EXECUTED in sandbox` and add `UNCONFIRMED: <the user's path> not run`. When
something cannot run there (their database, a service, their machine), hand
the user the exact command and say what each outcome means. Never change live
state, and never mark a finding as executed when it was not.

## Coverage, then ranking

Two separate stages. During the hunt, report every in-scope finding you are at
least 40% sure of, including small ones. Focus comes afterward, from ranking.
Before you finalize, re-open the line behind every finding and drop or
downgrade any you cannot anchor. Cite your own line for any structural claim.

## Output

Lead with a one-line verdict. Then the table, ranked by severity times
confidence:

| # | Confidence | Severity | Where | Evidence | What is suspect | How to verify |
|---|---|---|---|---|---|---|

- **Where** is `file:line` plus a symbol name, quoted from the material.
- **Evidence** is EXECUTED (you ran it), CITED (you quoted the line) or
  REASONED (inference). At most two REASONED rows in the main table.
- **Severity** reflects blast radius, not style.

Low-severity findings go in a second short table. Close with
`Coverage:` (what you read, which checks ran, which were skipped and why) and
`Not seen:` (files, callers or runtime state you could not access), even on a
clean pass. A clean verdict is valid: "Held under these N attacks", with the
failed attacks listed. Never pad. Present findings as written, without
softening, merging or pre-filtering, because the pass that wrote them is also
the pass presenting them.

## Adversarial mode

This mode prosecutes work already declared done and treats every sign-off,
including the user's, as proof only that nobody has attacked it yet. Read
`references/adversarial-mode.md` first. The core moves:

1. **Say the limit.** Claude is not independent of itself in one chat. Offer the
   fresh-chat packet.
2. **Quote the ask and every sign-off** verbatim before reading the work.
3. **Run what was never run,** and attack signed-off surfaces as a hostile
   first-time user: second theme, empty state, error path, double submit.
4. **Diff intent against delivery.** A requirement that quietly shrank to the
   named instance is a finding.
5. **Relevance gate.** Each finding names why this user will care, anchored in
   a standing instruction, a past correction, the project's own goal or a
   failure you executed in a flow they use. Generic-virtue findings go to a
   five-line appendix or are cut.
6. **List the failed attacks** with the run evidence that each survived.
7. **Never bless.** A clean result reads "The indictment fails: the work held
   under N attacks".

## The fresh-chat review packet

Offer it when Claude wrote the work, the stakes are real, or the user wants a
second opinion. Claude writes one fenced block to paste into a new chat. It
holds the user's criteria in their own words, the complete artifact, the bare
list of claims and a judge brief. It withholds the author's reasoning, its
confidence and any findings from this chat, so the fresh reader is not
anchored. Template and rules: `references/fresh-chat-packet.md`. Strip secrets
and private names first.

## After the review

Offer to deep-dive any item. Do not fix until the user picks items. Track a
ruling per finding:

| # | Finding | Ruling | Reason |
|---|---|---|---|
| 1 | | fixed / deferred / rejected | |

Findings with no ruling are open debt, so name the count when the review
closes. A finding that turns on a design call rather than a defect goes to
`council`. One that depends on an end-to-end flow gets traced with `arch-qa`
before you assert it.

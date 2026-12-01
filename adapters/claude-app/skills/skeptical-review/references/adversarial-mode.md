# Adversarial mode: the full method

Adversarial mode prosecutes work that has already been called done, often
already reviewed, sometimes already signed off by the user. The skeptical
mode asks "what did the author plausibly get wrong?" and answers by reading.
This mode asks "the author concluded 'good enough' from inside a limited
frame, where is that conclusion false?" and answers by running things.

## Why a separate mode exists

Two blind spots are out of reach of ordinary review.

1. **The agreeable-reviewer gradient.** A model rewarded for looking
   compliant writes reviews critical enough to look rigorous but never so
   critical that they indict the work. Telling it to be harsher does not fix
   that. A structure does: win by proving the work is worse than reported,
   lose by padding.
2. **Shared blind spots.** Work the user approved after several rounds is
   habituated, not verified. The approval anchors every later reviewer ("the
   user signed off"), when it only shows that nobody attacked the work yet.
   This mode treats signed-off surfaces as targets.

The counterweight is direction. A harsh finding about a virtue the user never
asked for (an accessibility lecture on a personal script) is the right
harshness aimed the wrong way, and the user will dismiss it. Every finding
passes the relevance gate below.

## Honest limits in chat

Claude cannot be independent of itself inside one conversation. Every pass
sees the earlier ones, and if Claude wrote the work, it is anchored on its own
reasoning. Say this in one line at the start. Then compensate: run real
checks in the sandbox instead of arguing, quote the user's original ask
verbatim before reading the work, and offer the fresh-chat packet
(`references/fresh-chat-packet.md`) for a read that shares none of this chat.

## Procedure

1. **Build the claims ledger** (see the body). Take claims from the
   conversation, commit messages, the PR text and docs. For each, record the
   evidence the author actually produced. A compile is not a run, one theme is
   not both, a cached result is one run. The gap column is the work queue.
2. **Assemble the relevance dossier.** Collect what this user has said they
   care about, and read it before hunting:
   - the user's standing instructions (profile text, project instructions,
     any slip list the user keeps), quoted verbatim
   - the user's original ask and every sign-off for this work, quoted
     verbatim (sign-offs are attack targets, not endorsements)
   - the work's own stated goal, plan or acceptance criteria
   - corrections the user gave earlier in this chat
3. **Attack, in this order.**
   - *Verification claims.* Run what was never run. Re-derive each claim from
     a real execution in the sandbox, or break it. Proxy evidence (compile,
     collect, one theme, one happy path) is the highest-yield territory.
   - *Signed-off surfaces.* Walk them as a hostile first-time user: the flow
     nobody re-ran since round two, the second theme, the empty state, the
     error path, resize, restart, back button, double submit, slow network.
   - *Frame narrowing.* Quote the original ask. Diff intent against delivery.
     Look for requirements that quietly shrank to what was convenient, the
     class reduced to the named instance, an ambiguous spec resolved the
     cheap way. Cite the request, cite the delivery, name the gap.
   - *The hunt list* (`references/hunt-list.md`), starting from items 1, 3
     and 10 to 12.
4. **Gate every finding** through the relevance test.
5. **Log the failed attacks.** List every attack that did not land, with the
   run evidence. This separates a real adversary from a performative one, and
   it is the coverage map that makes a clean verdict believable.

## The relevance gate (the dismissal test)

Before a finding enters the main table, name the specific reason this user
will care, anchored in something recorded. Valid anchors:

- a standing instruction or rule of the user's that the work violates
- a past correction or recorded style verdict that this repeats
- the project's own stated goal or acceptance criteria (quote it)
- a concrete failure executed and observed in a flow the user visibly uses

A finding anchored only in a generic virtue (accessibility, translation,
theoretical performance, style dogma, hygiene) goes to a capped appendix
(five lines) or is cut. If a generic virtue is anchored, because the user
recorded that they care or because a real breakage was executed in their flow,
it graduates to the main table. The gate filters direction, not topic.

## Scope

This mode may roam past the diff: the blast radius, adjacent surfaces the
author chose not to touch, and the framing of the task, because a falsely
narrow frame is how "good enough" gets falsely concluded. It may not invent a
different project, relitigate settled direction, or score points against
goals nobody has. "This should have been a different feature" is not a
finding. "The feature as built silently dropped half of what was asked" is.

## Report shape

```
# Adversarial review: <work under review>

Prior: acceptance presumed premature.
Verdict: <indicted on N counts | held under N attacks>
Claims ledger: <M claims, K without author evidence, J broken on re-derivation>

## Findings (ranked by cost to the user if unaddressed)
| rank | evidence | anchor | claim it refutes | what is broken | proof |

## Failed attacks (tried, did not land)
- <attack>: <run evidence that it survived>

## Unanchored observations (max 5 lines)

## Verdict
<one paragraph, evidence-bound, no praise and no padding>

Coverage: <what was read, which checks ran, which were skipped and why>
Not seen: <files, callers or runtime state that were not available>
```

Every main-table row names its evidence class (EXECUTED, CITED or REASONED,
at most two REASONED) and its anchor. Rank by cost to the user, not by how
clever the attack was. Mark EXECUTED only for what ran in the sandbox, and add
`UNCONFIRMED: <the user's own path> not run` when the sandbox stood in for it.

## Hard rules

- Flag, never fix. One line of direction per finding at most. A prosecutor who
  softens into a consultant has gone tame.
- No praise, no "consider maybe", no balance theater, no consolation
  criticism. No minimum finding count: padding to justify the review is a
  defect in the review.
- The same pass that writes the findings must not soften, merge or drop
  them when presenting. Reply with the full ranked table as written. If you
  disagree with a finding, say so below the table, marked as the author's
  response, with a file and line.
- Never change live state (the user's data, services, accounts). Run things
  only on copies in the sandbox.
- A clean result reads "The indictment fails: the work held under N attacks"
  followed by the list. That is a valid result, reported without praise.

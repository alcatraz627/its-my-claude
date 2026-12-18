---
brief: How to build a soft rail, a gate an agent can step past by itself but only through a deliberate, reasoned, logged skip per call. Read before writing a hook that blocks on a heuristic, or before giving a gate an escape.
triggers:
  - topic:hook-authoring
  - phrase:"soft rail"
  - phrase:"step past"
related:
  - conventions/hook-authoring-and-review.md
  - memory/global/feedback_hard_gate_earned.md
  - memory/global/feedback_guardrail_mute_risk.md
tier: 2
category: conventions
updated: 2026-12-18
stale_after_days: 180
---

# Soft rails

A soft rail is a gate that stops an agent by default and lets it through when the agent has a real reason, without asking the owner. Stepping past costs a deliberate extra step and leaves a written reason on record, so the easy path is to do the right thing and the hard path is still open. The owner asked for this shape on 2026-12-18: "a policy for agent soft-rails that can be jumped but discourage it".

## When a gate should be a soft rail

Use one when the check is a heuristic that will sometimes be wrong, and a wrong block would cost the agent real work. Those are the gates the owner's memory calls fuzzy: a mute is what makes them survivable, but a machine-wide mute turns the gate off for every session at once.

Keep the other two shapes for what they fit:

| Shape | Who gets past | Use it for |
|---|---|---|
| Hard block | the owner only (nonce, `approve push <nonce>`) | near-zero-mismatch, high-cost actions: push to main, protected commits, credentials |
| Soft rail | the agent, one call at a time | heuristic gates where a false fire is plausible: doc shape, wording, layout |
| Nudge or block-once | nobody needs to; it steps aside by itself | advice where a second attempt is already the agent's judgment (Stop gates) |

## The contract

1. **Blocks by default, every time.** A soft rail does not step aside on a retry. Retrying the same edit is not a decision; minting a skip is.
2. **The skip is a flag on the gate's own script:** `<hook> --skip <target> --reason "<why>"`. It is one Bash call the agent makes on purpose, before retrying.
3. **The skip covers one call.** It is bound to the target (a file, a command), the session that minted it, and a short expiry (ten minutes is the default). Using it deletes it.
4. **The reason is real.** At least six words and thirty characters; a thinner reason is refused. It says why this case is the exception, not that the agent wants through.
5. **Everything is logged** to `~/.claude/logs/soft-rails.jsonl`, one row per block, skip minted and skip used, with the rail name, target, session and reason. The block also goes to the hook ledger through `warn-log.sh`.
6. **The block message names the fix first** and the skip second, with the exact command filled in, so the agent never has to look the flag up.
7. **No `.no-*` mute file and no env switch for the agent.** The owner's off-switch is `hook-snooze.sh add <rail> ...`, which expires and needs the owner's approval. The rail checks it only when it is about to block.
8. **Fail open on bad input.** Malformed or missing input lets the call through, as every hook must (`conventions/hook-authoring-and-review.md` section B).

## Reading the log

A skip rate is the rail's health line. Many skips with similar reasons mean the matcher is wrong about a class of files: fix the matcher. Skips with thin or copy-pasted reasons mean an agent is treating the skip as the default: that is a mistake to record with `/atone`, not a reason to harden the rail.

## Rails built on this contract

- `scripts/hooks/guard-living-doc.py`: refuses an edit that adds a dated update line, a dated entry or a finished-history heading to a living status doc. Tests: `scripts/hooks/guard-living-doc.test.py`.
- `scripts/hooks/guard-structural-claim.sh`, rail `unsourced-url`: holds a reply that gives a link no tool call, tool result or owner message supplied (vendor console links composed from memory). Claims that CI is green with no CI read are only nudged (`unsourced-ci`). The fourth hold on the same link releases it with a note, so the Stop gate never traps a session.
- `scripts/hooks/doc-voice-gate.py`, rail `sibling-doc`: holds a new doc whose opening explains itself as a diff against a neighbour file ("what changes", "differs from"), since a reader arriving cold has not read the neighbour.
- `scripts/hooks/guard-policy.sh`, rail `ruling-hold`: holds a PR merge that a loaded standing constraint forbids, quoting the ruling. Deploys and messages that name a person a ruling excludes are only nudged.
- `scripts/hooks/allow-claude-ipc.py`, rail `ipc-owed`: holds an outside-infrastructure write (deploys, IAM, terraform, kubectl, remote POSTs) while a peer session's ask is still owed an answer.

The bash rails share `softrail_mint`, `softrail_take`, `softrail_log` and `softrail_snoozed` in `scripts/hooks/hook-common.sh`.

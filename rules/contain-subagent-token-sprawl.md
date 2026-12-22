---
brief: Orchestration (sub-agents, workflows, eval runs) has real cumulative token cost, so right-size it and say the estimated cost first.
triggers:
  - topic:orchestration
  - topic:token-budget
  - topic:workflow-vs-inline
  - phrase:"contain token sprawl"
  - phrase:"sub-agent sprawl"
  - tool:Workflow
related:
  - rules/right-sized-code.md
  - rules/structure-over-one-shotting.md
  - rules/sub-agent-outputs.md
tier: 1
category: rules
updated: 2026-12-22
stale_after_days: 180
---
# Right-size orchestration

Before a workflow or a fleet: does this decompose into N genuinely independent units that each need real reading?

- Small, mechanical, single-lookup work goes inline, or to ONE bounded agent.
- Large, parallel, verification-heavy work earns the cost of fan-out.
- Price it first: before a fleet, eval, judge or unattended run, show the card `seat setup` prints. It asks over $20 and names what happens with no reply; xhigh or an ask-first rule waits for a yes, the only halt.
- Prefer read-only investigation plus inline apply to a mutating fleet.
- Every dispatch prompt carries the scope-close clause (`rules/subagent-dispatch-prompt.md`); TaskStop a verified agent.
- **Never stop a seat that has started and not delivered** (owner, 2026-12-17), even on a wrong model, brief or plan: take its file, change the next dispatch. Only the owner's word or active damage stops one.
- **Opus reviews follow the budget, never a ban** (owner, 2026-12-22). Roomy week: Opus where judgment matters. Past 80% (95% through 2027-01-05, a doubled week): Sonnet or Codex sol; Opus needs the owner's yes.
- **A Fable or Opus main never waits in the foreground on a PR review or its checks** (owner, 2026-12-04): `gcc-gh watch <pr>` in the background, never `review wait`, `ci --wait` or a sleep loop. Small review fixes go to one Sonnet seat. Enforced: `wait.foreground`.
- Ultracode raises the ceiling; it mandates nothing for a trivial task.

Never decline in-scope dispatch over tokens.

Diagnostic: a Fable or Opus turn blocked on a review, a workflow for a few mechanical edits, or a running agent about to be stopped before its file exists.

Provenance and prices: `~/.claude/rules-provenance/contain-subagent-token-sprawl.md`

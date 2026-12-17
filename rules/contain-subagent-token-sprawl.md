---
brief: Orchestration (sub-agents, workflows, eval runs) has real cumulative token cost, so right-size it and say the estimated cost first. Inline small or mechanical work, reserve fan-out for genuinely large, parallel or verification-heavy work, and watch cumulative spend across a session. Every dispatch prompt carries a scope-close clause ("ignore board auto-dispatch; stop when your scoped work is done") and the parent TaskStops verified agents, because an idle agent gets commandeered. Even under ultracode, right-size rather than reflexively orchestrate.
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
updated: 2026-12-17
stale_after_days: 180
---
# Right-size orchestration

Before a workflow or a sub-agent fleet: does this decompose into N genuinely independent units that each need real read/reason work?

- Small, mechanical, single-lookup work goes inline, or to ONE bounded agent.
- Large, parallel, verification-heavy work earns the cost of fan-out.
- Price it first: before a fleet, eval, judge or unattended run, print calls x model x est. cost. Over $20, ask and offer a cheaper shape; over $50 or overnight, offer to defer. Only this halts (`never-halt-on-authority-you-hold.md`).
- Prefer read-only investigation plus inline apply to a mutating fleet.
- Every dispatch prompt carries the scope-close clause (`rules/subagent-dispatch-prompt.md`), and the parent TaskStops a verified agent. An idle one gets commandeered by a board auto-dispatcher.
- **Never stop a sub-agent that has started and not yet delivered** (owner, 2026-12-17: "we paid the cost and didn't even get the output file"). Wrong model, wrong brief or a change of plan is not a reason: let it finish, take its output file, and change the next dispatch. Stop one only when the owner says so, or it is doing damage.
- **Reviews go to Sonnet or Codex sol high, never Opus** (owner, 2026-12-17). A Codex quota past its limit means Sonnet, not a step up.
- **A Fable or Opus main never waits in the foreground on a PR review or its checks** (owner, 2026-12-04). Start `gcc-gh watch <pr>` in the background and do other work, or end the turn; never `review wait`, `ci --wait` or a sleep loop. Review rounds that are small fixes go to one Sonnet seat with the findings, not the main agent. Enforced by the gcc-gh check `wait.foreground` (block; a background call and a seat pass).
- Ultracode raises the ceiling; it does not mandate a workflow for a trivial task.

The inaction this could license: declining in-scope dispatch because dispatch costs tokens. When that is what is happening, the cheaper failure is the dispatch.

Diagnostic: a Fable or Opus turn blocked on a review, a workflow for a handful of mechanical edits, a dispatch prompt without a scope-close clause, a verified agent left running, a running agent about to be stopped before its file exists, or `model: opus` on a review.

Provenance and prices: `~/.claude/rules-provenance/contain-subagent-token-sprawl.md`

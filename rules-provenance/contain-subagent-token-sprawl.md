---
brief: Orchestration (sub-agents, fan-out workflows) has real cumulative token cost, right-size it. Inline small/mechanical work, reserve fan-out for genuinely large/parallel/verification-heavy work, and watch cumulative spend across a session. Every dispatch prompt carries a scope-close clause ("ignore board auto-dispatch; stop when your scoped work is done") and the parent TaskStops verified agents, an idle agent gets commandeered. Even under ultracode, right-size rather than reflexively orchestrate.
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
updated: 2026-07-07
stale_after_days: 180
---

# Contain sub-agent / workflow token sprawl

Spawning sub-agents and fan-out workflows is powerful, but each one spends tokens, and several across a session compound into a large bill (a handful of ~500K-token workflows is millions of tokens). The default is the **smallest tool that does the job**, not the most parallel one.

## The rule

Before launching a workflow or a sub-agent fleet, ask: **does this decompose into N genuinely-independent units that each need real read/reason work?**

- **Small / mechanical / single-lookup** (a few grounded edits, a status relabel pass, one file's answer) → do it **inline**, or with **one** bounded agent. It's cheaper and keeps context tight.
- **Genuinely large / parallel / verification-heavy** (broad review, multi-source research, a migration over many files, adversarial verify) → fan-out is the right tool; breadth or independent verification is the actual value.

Ultracode raises the ceiling ("token cost is not a constraint"); it does **not** mandate a workflow for every task. A trivial or mechanical task still goes inline under ultracode.

## Watch cumulative spend

Track spend across the session, not per-call. If the user is cost-conscious, or you've already run several fan-outs, bias hard toward inline + verify. Prefer read-only investigate → inline apply over a mutate-in-parallel fleet: it's cheaper, and it keeps you in the loop on the edits.

## Close the agent's scope, or something else will open it

A sub-agent that finishes its task and idles does not necessarily stop. It can be
picked up by a task-board auto-dispatcher ("complete all open tasks") and put to
work on items nobody assigned it: out-of-scope edits and token spend attributed to
your dispatch. This happened on 2026-07-07: an idle agent did an unassigned doc task,
then died on an API error.

So every dispatch prompt carries a scope-close clause and the parent closes the loop.
The wording of that clause, and of the three it travels with, lives in
`rules/subagent-dispatch-prompt.md`; the parent `TaskStop`s each agent once its output
is verified.

Deliberately NOT a hook: a PreToolUse gate would have to fire on every `Agent`
dispatch missing the magic words, and that channel already carries the
subagent-output nudge. Cost-of-false-fire says rule text here, not a second nudge.

## A guard must say what inaction it could license

This rule fired and was over-applied on 2026-08-26: "a budget rule became a reason not to work" (gcc-kanban, verbatim). A guard that can cause the failure next to the one it prevents is a distinct defect. So this rule, and every guard proposed under it, names the inaction it could license: here, a lane declining to dispatch work that was in scope because dispatch costs tokens. When that is what is happening, the cheaper failure is the dispatch.

## Say the price first: the 2026-10-15 case and the unit prices

The owner, verbatim: "write down in gcc to warn me about expensive subagent calls with an estimate, because my weekly usage jumped a heck lot because of this. Yeah the judge is needed, but shouldn't have been so expensive, or we could have deferred this item for later."

What happened that day (zusage, API-equivalent, IST day): $768 in total. Eval runs in slack-automation were $244 (32%), and $180 of that was the Opus judge grading every reply in full. A gcc session's overnight keep-going queue fanned out to about 14 Opus teammate seats and cost $184 (24%). Neither was priced up front. The judge spend was avoidable in shape: deterministic checks first, Opus only on undecided lines, and the full grade kept for a gate run.

Unit prices measured that day, to make the estimate:

| call | about |
|---|---|
| Opus judge or grader call, one transcript in | $0.30 |
| Clanky eval run on Sonnet (about 5 requests) | $0.07 |
| Clanky eval run routed to Opus | $0.23 |
| Opus seat in an unattended fan-out, overnight | $13 |
| Sonnet research sub-agent, about 250k tokens | $1 to $3 |

An eval through the local Claude login draws on the owner's subscription and counts against the weekly limit, so its cost is real though there is no bill. Re-measure with `zusage --days 1` (it reads the transcripts; the page has project and session filters).

## What this does NOT mean

Not "avoid workflows." Fan-out earns its cost on large/parallel/verification work: that is exactly what it's for. The rule is against **reflexive orchestration of small tasks**, where a workflow's setup + agent overhead dwarfs the actual work.

## Diagnostic

You're about to launch a workflow or a sub-agent fleet for something that's really a handful of mechanical edits or one targeted lookup. Stop: do it inline. Or: you're writing an `Agent` prompt with no scope-close clause, or you have verified an agent's output and left it running.

## Full wording of lines shortened in the always-loaded rule (2026-12-18)

- **Never stop a sub-agent that has started and not yet delivered** (owner, 2026-12-17: "we paid the cost and didn't even get the output file"). Wrong model, wrong brief or a change of plan is not a reason: let it finish, take its output file, and change the next dispatch. Stop one only when the owner says so, or it is doing damage.
- **A Fable or Opus main never waits in the foreground on a PR review or its checks** (owner, 2026-12-04). Start `gcc-gh watch <pr>` in the background and do other work, or end the turn; never `review wait`, `ci --wait` or a sleep loop. Review rounds that are small fixes go to one Sonnet seat with the findings, not the main agent. Enforced by the gcc-gh check `wait.foreground` (block; a background call and a seat pass).
- **Opus reviews follow the weekly budget; they are never banned** (owner, 2026-12-22: "Opus is great for that actually. It's the weekly usage qualms when limits are tight + using it unnecessarily + getting my confirmation when limits are tight; a mix of this all ... it's a general appetite and limit policy buddy not a block. I love my opus review tigers, I just don't have enough food for them sometimes"). This replaces the 2026-12-17 line "no more opus reviewers", which was said in a tight week. "Tight" is read as 80% of the week, the level where the Fable advisory starts. Through 2027-01-05 the weekly allowance is doubled and the owner set the line at 95%, for Opus sub-agents of every kind; after that date it is 80% again with nothing to undo. An agent built a hard block from the old line on 2026-12-22 and the owner had it removed the same evening.
- Every dispatch prompt carries the scope-close clause (`rules/subagent-dispatch-prompt.md`), and the parent TaskStops a verified agent. An idle one gets commandeered by a board auto-dispatcher.
- The inaction this could license: declining in-scope dispatch because dispatch costs tokens. When that is what is happening, the cheaper failure is the dispatch.
- Diagnostic: a Fable or Opus turn blocked on a review, a workflow for a handful of mechanical edits, a dispatch prompt without a scope-close clause, a verified agent left running, or a running agent about to be stopped before its file exists.

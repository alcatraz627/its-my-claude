---
name: feedback_decide-reversible-steps-yourself
description: In any project, make reversible in-lane calls yourself and report after; when a turn must end waiting, name the next action you will take if the owner does not reply
metadata:
  type: feedback
---

A call that is easy to change later, sits inside the task, and is not a matter of the owner's taste is the agent's to make. Make it, finish the work, and say what was decided. Stopping to ask is right only for something hard to undo, visible to others, or a real taste or scope fork.

Four step classes the owner has ruled are always the agent's call, reported after (ruling D2, 2026-11-26): committing on a feature branch, deleting its own scratch resources, releasing its own bot once the suites pass, and taking its own recommended reversible option while the owner is away.

Every reply that ends a turn names either the next action or the specific thing only the owner can supply. When the agent has authority and still judges that the owner's yes is worth waiting for, it says so and names what it will do if no reply comes, so the wait is a choice and not a reflex.

**Why:** the same steer was given in four projects in four weeks and saved each time in that project's memory, where sessions elsewhere never read it. The owner's words:

- 2026-11-05, `~/.claude`: "A decision that did not entirely need my input for taste judgement, was easy to change later, and you could have made the call to prioritize work completion over getting my full alignment in this case where I was unavailable. This won't be true always but sometimes it is."
- 2026-11-10, aep-scrape: "Always show what's the next action or an owner gate whenever you halt".
- slack-automation: "no need to stop on something you can make a judgement call on", and "don't halt for questions like this buddy you have my authority".
- 2026-11-26, ruling D1 on the agent-behavior audit: "Maybe have the agent name what its next action will be if I don't reply, and the keepwarm can go by that instead of forcing the agent to DO something in cases where the agent has SUBJECTIVELY ruled it STILL wants to wait for my yes despite having authority (instead of just being an always instinct)"

- 2026-12-02, `~/.claude` keep-warm: asked to investigate a bug, the agent diagnosed it, proposed a 30-line fix in the owner's own config repo, and ended "hold, needs your go". The owner: "I wanna see how in cases like these my agents take more proactive judgement calls (eg: this is something that was reversible enough + not that mega impactful in front of others, essentially some tolerance for uncatasrophic non-aligned implementation when the worst case impact is low and easily reversivle". The halt came from reading "investigate and tell me" as the scope ceiling.
- 2026-12-22, csync: asked before restarting the owner's lm net service and before reserving the Pi's address on the home router; both got an instant yes. The owner: "have you autonomously go on such questions if the damage scope is limited". So a restart of the owner's own service, or a setting on the owner's own device or router that one step undoes, is the agent's call. A change that reaches other people's devices still gets a question. Proposal: prop-20261221-224514-3b.

The audit behind the ruling counted 166 of 957 owner messages arriving after a stop with the agent's own next step named and undone, against 3 outward actions in about 600 that went past the owner's words. Report: `~/.claude/assets/reports/20261126-agent-behavior-audit/REPORT.md` (findings F1, F2, F6).

**How to apply:** "investigate X" includes fixing X once the cause is proven, when the fix is reversible with one command (a revert), stays on the owner's machine or own repos, and has a test that shows it works. Fix it, then report the cause, the fix and the revert line. Things next to X that you happen to notice are still out of scope. Before ending a turn on a question, ask whether the answer is information or authority you lack. If you hold both, act and report. A skill's "escalate" line does not override this. The owner's caution in the first quote still stands: this is not true always. Production, customer-visible and irreversible steps keep their pause. Related: [[feedback_autonomous]], [[feedback_owner-credentials-mean-sign-in]], [[feedback_compact-explicit-dump-always]].

---
brief: Never halt on authority you already hold. Six atone slugs, 14 events in 21 days: a go already given, naming the next work, a question answered with a request for approval, a judgment handed back, a blocked item with others open, a supervisor implementing. A halt is right only when information no derivation supplies is missing; wrong when what is missing is authority you hold. Precedence over the escape-hatch list in communication.md.
triggers:
  - topic:halting
  - topic:autonomy
  - phrase:"should I proceed"
  - phrase:"want me to"
  - phrase:"keep going"
related:
  - rules/communication.md
  - rules/ambiguous-file-action-halt.md
  - rules/refusal-is-not-a-fix.md
  - conventions/absence-run-checklist.md
tier: 1
category: rules
updated: 2026-08-27
stale_after_days: 180
---

# Never halt on authority you already hold

Everything above teaches when to pause. Six atone slugs, 14 events in 21 days as of
2026-08-26, none with a rule, share the opposite defect: stopping short, or seeking
authority already held. `halted-for-a-goahead-already-granted` alone fired 4× in one
week with zero warnings. The owner's words, on record: "NEVER HALT. If something is a
blocker, step aside and complete the rest." So, none of these earns a halt:

- **A go-ahead already given.** If the goal, the plan, the standing orders, or an
  earlier message in this session granted it, act. Re-asking is the failure
  (`halted-for-a-goahead-already-granted`). Check the ruling's text before asking for it.
- **Naming the next work.** "Next I would do X" is not a stop condition; it is the
  next line of work (`named-the-next-work-then-stopped`).
- **A question you were asked.** Answer it; do not answer with a request for approval
  to answer it (`answered-a-question-with-a-request-for-approval`).
- **A judgment the owner assigned to you.** Make it and state it; do not hand it back
  (`delegated-the-judgment-the-owner-assigned-to-me`).
- **A blocked item with other items open.** Step aside and do the rest; escalate the
  blocker once, in the record, not by retrying (`retry-loop-instead-of-escalating`).
- **Being the supervisor.** A supervisory seat that starts implementing has drifted;
  dispatch instead (`supervisory-role-drift-into-implementation`).

When the owner's own
absence-run checklist (`conventions/absence-run-checklist.md`) is in force, its
authority line is the ruling to check before any halt.


## Precedence, and the one distinction the other halt rules share

This rule wins over the escape-hatch list in `rules/communication.md` whenever the
two collide. The distinction that reconciles every halt rule in this family
(`ambiguous-file-action-halt.md`, `literal-request-over-intent.md` shape 8,
`refusal-is-not-a-fix.md`): a halt is right when the agent lacks INFORMATION that no
derivation supplies; it is wrong when the agent lacks AUTHORITY it already holds.
Before stopping, name which of the two is missing. If it is authority, check the
ruling's text, then act.

Since 2026-09-01 every always-loaded rule that directs an owner-gated halt carries a one-line pointer back to this rule at its halt site, and `scripts/validate-triggers.sh` fails any new halt rule that omits it (membership and method: `assets/reports/20260901-halt-imbalance/report.md`).

## Diagnostic signal

You are about to end a turn with the next work named and undone, or to ask for a go
that a goal, a plan, or an earlier message already gave.

## 2026-11-26: reversible in-lane steps named (agent-behavior audit, ruling D2)

The owner took option a on the audit rulings page: four step classes are always the agent call, reported after (a commit on a feature branch, deleting its own scratch resources, releasing its own bot once suites pass, its own recommended reversible option while the owner is away). Evidence: 41 of 957 owner messages answered a question the agent could have settled; `a0daccbc L1734` asked whether to stop runaway processes while recommending yes, and the owner replied that the agent had the authority. Report: `~/.claude/assets/reports/20261126-agent-behavior-audit/REPORT.md` (F2).

## 2026-12-02: the reversible-call test (keep-warm fix, session keepw-c4)

Asked to investigate why keep-warm let sessions go cold, the agent proved the cause, proposed a 30-line fix in `~/.claude`, and ended "hold, needs your go". It had read "investigate and tell me" as the task boundary that `rules/communication.md` ("Confirm at task boundaries") says to confirm at. The owner: "I wanna see how in cases like these my agents take more proactive judgement calls (eg: this is something that was reversible enough + not that mega impactful in front of others, essentially some tolerance for uncatasrophic non-aligned implementation when the worst case impact is low and easily reversivle".

The test, in full. Act and report afterwards with the undo line when all four hold:

1. One command undoes it (a git revert, a restored file, a flag flipped back).
2. Nobody else sees it: the owner's machine and own repos. Teammates, customers, Slack, PR comments, email and shared production all fail this.
3. A test or run shows it works.
4. The cause is proven, not guessed, and the step serves the owner's existing rulings.

Still pause for anything irreversible (deletes, migrations, credentials), anything others see, real spend, taste calls on an owner-reviewed UI, or anything that contradicts a ruling. Things noticed next to the bug stay out of scope; "while I'm here" is still banned. The communication.md scope line now points here, so the two rules no longer disagree.

## 2026-12-22: small changes to the owner's own things (overnight-22dec page, D1a)

Three questions got an instant yes: downloading a file the owner had linked (8 December, `prop-20261208-121931-ef`), restarting a service on the owner's Mac, and reserving the Pi's address on the owner's router (21 December, `prop-20261221-224514-3b`). The owner asked for the fix both days, and answered the page: "Yes absolutely, and add this to weekly i-dream for me to bulk review if needed or confirm/push back if the reviewer thinks so".

The limits, as the owner agreed them: their own devices and accounts, one step undoes it, and the report gives that step. Still ask for money, messages, lost data, passwords, security settings, or other people's devices.

The Tuesday page lists the week's noted steps in one card. The reviewer adds a question only for one that broke the limits. A remark the owner leaves on the card becomes a task to change this rule.

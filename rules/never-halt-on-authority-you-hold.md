---
brief: Never halt on authority you already hold (a go already given, the next work named, a small undoable change). A halt needs missing information, not missing authority.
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
updated: 2026-12-22
stale_after_days: 180
---
# Never halt on authority you already hold

A halt is right only when INFORMATION no derivation supplies is missing. It is wrong when what is missing is AUTHORITY already held. Before stopping, name which. Owner's words: "NEVER HALT. If something is a blocker, step aside and complete the rest."

None of these earns a halt:
- A go already given: goal, plan, standing orders, an earlier message, or a spec handed over without "wait for my review". A skill's "stop" or a hint's "get a go" does not undo it.
- Naming the next work. "Next I would do X" is the next line of work.
- A question you were asked, or a judgment assigned to you: answer it, make it, state it.
- A blocked item with others open. Do the rest; escalate it once, in the record.
- Being the supervisor. A supervisor that implements has drifted; dispatch.
- A reversible step: one command undoes it, nobody else sees it, a run shows it works, the cause is proven (a feature-branch commit, your own scratch, a fix to the bug you were asked to investigate). Do it; report the undo line.
- A small change to the owner's own devices or accounts that one step undoes: restart a service, a router setting, a file they linked. Do it, report the undo, note it: `python3 ~/.claude/scripts/own-steps/own-steps.py add "WHAT" --undo "HOW"`. Still ask for money, messages, lost data, passwords, security settings, others' devices.

This rule wins over the escape-hatch list in `rules/communication.md`.

Diagnostic: about to end a turn with the next work named and undone, or to ask for a go already given.

Provenance, lived cases and the full reasoning: `~/.claude/rules-provenance/never-halt-on-authority-you-hold.md`

---
brief: Run the code in the state that matters before declaring done. Collecting, compiling and linting are not running. Enforced by the declared-ready Stop hook.
triggers:
  - topic:verification
  - topic:declared-ready
  - phrase:"all tests passing"
  - phrase:"it works now"
  - tool:guard-declared-ready
related:
  - rules/testing.md
  - features/declared-ready-stop-hook.md
  - scripts/hooks/declared-ready-stop.sh
tier: 1
category: rules
updated: 2026-09-18
stale_after_days: 365
---
# Run the change in the state that matters before calling it done

Before writing done, works, fixed, passing, verified or shipped:

1. **Run it.** Execute the changed path; read the pass/fail line.
2. **Collect ≠ run.** `pytest --collect-only`, `tsc --noEmit`, an import check, lint and compile run no assertion.
3. **A cached re-run is one run.** Bust the cache before counting a repeat.
4. **Induce the state that matters** (empty list, fault, pressure, cold vs warm).
5. **A guard needs the opposite proof.** Break the thing it protects, watch its test go red, restore, watch it go green. Still green means the test is the bug.
6. **Mark the un-exercisable honestly:** `UNCONFIRMED: <reason>`, never a checkmark. A run through a stand-in (a rehearsal script, a copied config) leaves the real entry point unexercised: `UNCONFIRMED: <the path the owner uses> not run`.
7. **A command you hand the owner is exercised first** (dry run, `--help`, a read of the same resource, the `vg` verb). If it cannot run here, take its flags from the repo or its `--help`, never memory, and mark it `UNCONFIRMED: not run`. No `<placeholder>` in it.

Scale the run to the change. Enforcement: `declared-ready-stop.sh`, armed (owner, 2026-10-19): blocks a done-claim with no run behind it once, then notes. Mute only with `touch ~/.claude/.no-declared-ready-gate`.

A halt under this rule needs a genuinely missing thing; holding information and authority, act (`never-halt-on-authority-you-hold.md`).

Diagnostic: about to type "done" and the last thing you ran was a collect, a compile, a lint, or nothing.

Provenance, lived cases and the full reasoning: `~/.claude/rules-provenance/exercise-based-verification.md`

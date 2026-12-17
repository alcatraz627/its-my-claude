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

Before writing done · works · fixed · passing · verified · shipped:

1. **Run it.** Execute the changed path and read the pass/fail line.
2. **Collect ≠ run.** `pytest --collect-only`, `tsc --noEmit`, an import check, a lint, a compile execute no assertion. Never call a suite green off a collect.
3. **A cached re-run is one run.** Bust the cache or vary the key before counting a repeat.
4. **Induce the state that matters** (empty list, fault, pressure, cold vs warm) rather than inferring from the happy path.
5. **A guard needs the opposite proof.** Break the thing it protects, watch its test go red, restore, watch it go green. A mutation that stays green means the test is the bug.
6. **Mark the un-exercisable honestly:** `UNCONFIRMED: <reason>`, never a checkmark. A run through a stand-in (a rehearsal script, a log line, a copy of the config, another environment) leaves the real entry point unexercised; name it the same way: `UNCONFIRMED: <the path the owner uses> not run`.

7. **A command you hand the owner to run is exercised first** (a dry run, `--help`, a read of the same resource, or the `vg` verb). If it cannot be run from here, take its flags from the same subcommand used elsewhere in the repo (grep first) or from its `--help`, never from memory, and mark it `UNCONFIRMED: not run`. A `<placeholder>` left in it breaks it in zsh. The Stop hook `owner-ask-content-stop.py` adds a note (never a block) when a shell fence holds one, or a gcloud `add-iam-policy-binding` with no `--condition`.

Scale the run to the change (typo → syntax check; transform → smoke test with real data). Enforcement: `declared-ready-stop.sh`, armed (owner, 2026-10-19: keep it armed). It blocks a done-claim with no run behind it once per claim, then demotes to a soft note. Mute it only with `touch ~/.claude/.no-declared-ready-gate`; the SessionStart brief lists muted gates.

Diagnostic: about to type "done" and the last thing you ran was a collect, a compile, a lint, or nothing.

Provenance, lived cases and the full reasoning: `~/.claude/rules-provenance/exercise-based-verification.md`

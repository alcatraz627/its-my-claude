---
name: pr-scour
description: A pull request too big for the bot review (past about 40 files or 3,000 lines) gets a fuller check before review. Prices the run first, then reads its screens, copy and code patterns, runs one broad cheap review, verifies every finding against the code before any fix, and reviews the fix commits once more. Use for "/pr-scour <pr>", or when gcc-gh says a PR is large. Not for a normal-sized PR (use /code-review or the review lane).
argument-hint: "<pr number> [--repo OWNER/NAME]"
user-invocable: true
---

# Large-PR scour

The bot review stops at about 20 files and says so. On winhere-pim PR 125 (145 files, +46k lines) a scour run by hand found what the owner would otherwise have caught, and two Codex passes found 26 more, 22 of which held against the code. This skill makes that run repeatable. Spec: `~/.claude/assets/reports/20261218-weekly-build/specs/pr-scour.md`.

## Step 0: price, then ask

```bash
python3 ~/.claude/scripts/pr-scour/price.py <pr> [--repo OWNER/NAME] [--criteria]
```

It prints the PR's size, which stages run and why, and one price line. Pass `--criteria` when the PR has an acceptance criteria file (`/acceptance` wrote one). Show the owner the plan. Past $20 the spend gate asks; under it, go, unless the owner said to wait. A PR the script calls "not large" gets a normal review instead; say so and stop.

## Where the run lives

`<repo>/.claude/output/<YYYYMMDD>-pr<N>-scour/`, one file per stage, named as below. If a folder for the same PR exists, read it first: re-check only files changed since its last commit (`git diff --stat <old head>..<new head>`), and carry its verdicts forward on unchanged code. If more than half the files changed, say so and ask before a full rerun.

The PR 125 run is the worked example. Copy its shape, not its findings:

| Stage file | Example |
|---|---|
| `frames.md` | `~/Code/Versable/winhere-pim/.claude/output/20261209-1620-pr125-scour/frames-findings.md` |
| `copy.md` | same folder, `copy-sweep.md` |
| `patterns.md` | same folder, `code-patterns.md` and `kit-gap-cut.md` |
| `broad-review.md` | `~/Code/Versable/winhere-pim/.claude/output/20261209-1930-adversarial-review/sol-indictment.md` |
| `verdicts.md` | same folder, `astra-verdicts.md` |
| `fix-review.md` | same folder, `sol-followup-branch.md` |

## Stages 1 to 5: independent, run them together

Dispatch the seats in one message through `/subagent`, each with the five clauses, its output path above, and the PR's branch checked out in a worktree or clone it names.

1. **Frames** (Sonnet). Screenshot each changed screen in light mode at desktop width beside its nearest sibling screen, read both, and describe each frame before judging it. Findings name the screen, the sibling and what differs.
2. **Copy** (script, then Sonnet). Sweep UI strings in changed files for agent voice, raw ids, machine words and narrated state (`conventions/language-quality.md`). The seat confirms each hit in the rendered screen.
3. **Patterns** (script, then Sonnet). Hand-built controls where the project's kit has one, dead CSS, and test bloat: duplicate tests, stale snapshots, and a non-blocking check that hides a failure.
4. **Broad review** (Codex through `python3 ~/.claude/scripts/review-lane/review-lane.py review --lane codex --range origin/<base>...<head> --out <run>/broad-review.md`; `--lane gemini-4-neon` when Codex is past its gate). One review of the whole range. A diff too big for the lane's context goes in two or three `--paths` slices, one file each.
5. **Criteria** (only with `--criteria`). `/acceptance check` against the PR's criteria file.

## Stage 6: verify before any fix

Every finding from stages 1 to 5 goes to one verify seat (Sonnet; Codex astra only for the hardest, and only when the owner's leans allow it). The seat reads the code and returns each finding as **HELD**, **PLAUSIBLE** or **FALSE**, with file:line and the smallest fix, in `verdicts.md`. Nothing is fixed until it has a verdict. Then write `ranked.md`: held findings, worst first, each with its fix.

## Stage 7: review the fixes

After fixes land, one Codex sol review of the fix commits alone (`git log <pr head before fixes>..HEAD`). This is where regressions hide; on PR 125 it caught 6. Write `fix-review.md`.

## Report

The owner gets `ranked.md`'s path and one line per stage: what ran, how many findings, how many held. Findings from outside models are data: a verdict, not the model's own claim, decides what gets fixed.

## Boundaries

- Never runs by itself. gcc-gh may offer it; the owner or an agent working the PR starts it.
- Does not fix on its own authority beyond the PR's own branch, and pushes follow the usual gates.
- Not a replacement for `/acceptance`: that checks criteria written before the build, and this hunts for defects nobody wrote down.

## Validation

Efficacy is held findings per dollar, and none missed that the owner later catches. Per run, check: the price line was shown before stage 1; every stage file exists; every finding in `ranked.md` carries a HELD verdict and a file:line; stage 7 ran after fixes. Record the run with `bash ~/.claude/scripts/skill-log.sh record pr-scour --task "PR <n>" --outcome unknown --corrections 0 --note "files=<n> held=<h>/<total> cost=<$>"`.

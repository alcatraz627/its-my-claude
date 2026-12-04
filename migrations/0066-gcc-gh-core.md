---
migration: 0066
title: gcc-gh, one hook and one table for git and GitHub checks
session: desig-prs-7c@2026-12-04
status: complete
date: 2026-12-04
---

# Migration 0066: gcc-gh core

## Why

Git and GitHub behaviour was held by about sixteen separate hooks. Each parsed `gh pr create` its own way, each had its own mute file, and Switchboard could see five of them. A pull request that failed three checks was refused three times in a row. Nothing held `gh pr merge` at all, and three pull requests merged past the review round limit with findings the owner was meant to see. The review reader could print "0 findings" for a review nobody finished.

Owner ruling 2026-12-04: one core named gcc-gh, working with `gh` alone, with vg and Clanky as providers behind the same verbs, checks that can be promoted into Clanky and vg, and levels that can be changed in one place.

## What changes

| From | To | Why |
|---|---|---|
| No single answer to "where does this PR stand" | `scripts/gcc-gh/gcc-gh status <pr>` prints one word (CLEAR, FINDINGS_OPEN, NO_VERDICT and so on) with an exit code | Every surface says the same word |
| `gh pr merge` ungated | The gcc-gh hook refuses a merge unless the word is CLEAR and the repo is one an agent may merge; `gcc-gh allow merge` records the owner's words for one head | The ungated merge let findings through |
| `guard-pr-title-tags.sh`, `guard-github-agent-marker.sh`, `guard-gh-prose.py` and `ui-pr-screenshot-nudge.sh` each registered in `settings.json` | One registration, `gcc-gh hook`, on `Bash\|mcp__github__.*`; the four scripts are rows in `scripts/gcc-gh/checks.json` and run as before | One refusal that lists every failed check; one level per check |
| `guard-user-commit.sh`, `guard-commit-signature.sh`, `prevent-unsolicited-index-manipulation.sh`, `warn-git-add-enumeration.sh` and `guard-git-push.sh` each registered | Rows of the same table, run by the same hook | One place for every git check |
| Rules with no check: destructive git commands, the Actions budget, a local review before a PR, worktree placement | `scripts/gcc-gh/rules.py`, four rows at `nudge` | The rule had no instrument |
| No command for failed checks, findings, what is deployed, or what could be cleaned up | `gcc-gh ci`, `review`, `deploy`, `tidy` | One interface with or without vg and Clanky |
| Levels spread over mute files | A Switchboard switch per check in the group "Git and PRs" (`gh.<check>`: off, nudge, block, per repo or global), with the row's `level` as the starting value | One place to tune, and only the owner can change it |
| `pr-review-gate.py` did not read the reviewing model | It records `pr["model"]` from the review footer | Only a claude model's clean pass is CLEAR |
| `settings-registration.test.sh` required `guard-gh-prose.py` in `settings.json` | It also accepts a gate bound through the gcc-gh table when its row is not off | The gate moved, the guard still holds |

## What does NOT change

- The four moved scripts, their own tests, their mute files and their wording.
- `pr-review-gate.py` still does the tracking, waiting, wake-up and the ledger of answers. gcc-gh imports it.
- `scripts/pr/ready-to-merge.py` (migration 0063) keeps its full report. gcc-gh reads its blockers for branch rules, review threads and local commits and does not copy them.
- The push approval flow: `guard-git-push.sh` still prints the nonce and `push-approve-ask.sh` and `push-approve-prompt.sh` still accept it.
- Switchboard policy keys and `guard-policy.sh`.

## Verification

- [x] `bash ~/.claude/scripts/gcc-gh/gcc-gh.test.sh` passes (67)
- [x] `pol.sh get gh.pr_screenshots` returns `block`, and `gcc-gh checks` lists all 15 rows with their switch
- [ ] UNCONFIRMED: the "Git and PRs" group as drawn in the Switchboard menu bar panel. The panel renders from the registry, which now holds the 13 entries; nobody has looked at it.
- [x] `gcc-gh ci`, `review`, `deploy` and `tidy` run against real winhere-pim pull requests and the winhere checkout
- [x] The hook, fed a real `git push --force` to main, runs the push gate and adds the destructive-git reminder
- [x] The same tests go red against a copy that never refuses and never says CLEAR (9 failures)
- [x] `bash ~/.claude/scripts/hooks/pr-review-gate.test.sh` passes (137)
- [x] `bash ~/.claude/scripts/hooks/ui-pr-screenshot-nudge.test.sh` passes (56)
- [x] `bash ~/.claude/scripts/hooks/settings-registration.test.sh` passes (18)
- [x] `gcc-gh status` on real pull requests: winhere-pim#113 CLEAR, #114 PAST_CAP, #112 NOT_OPEN
- [x] The hook, fed a real bare `gh pr edit 114 --body`, refuses once and lists the attribution and screenshot checks together
- [x] The registration fires in a live session: on a real `gh pr create` it added the local-review reminder (and showed that the check read the checked-out branch when `--head` named another, since fixed).

## Indices updated

- [x] `MIGRATIONS.md` row added
- [x] `FOLDERS.md`: census regenerated; no new top-level directory
- [ ] `NAMESPACE.md`: not affected, no part added or retired
- [x] `LOOKUP.md`: rows for `features/gcc-gh.md` and `conventions/pr-screenshots.md`
- [ ] `rules/00-index.md` / `skills/00-index.md`: not affected, no rule or skill moved

## Rollback

```bash
# Put the four registrations back and drop the dispatcher:
git -C ~/.claude revert <this commit>
# Or silence the dispatcher only (the four checks stop running too):
touch ~/.claude/.no-gcc-gh
```

Consider it if a new session shows a PR check that used to fire and no longer does.

## Phases

1. **status and the merge gate** ✅
2. **PR open and edit checks through one hook** ✅
3. **ci, review, deploy and tidy verbs; commit and push hooks as rows; the rules that had no hook** ✅
4. **Switchboard switches for every check** ✅
5. **Docs in vg and slack-automation; the same checks callable from Clanky's CI and from vg; `deploy` asking Cloud Run or Render what is live** ✅

Phase 5 closed on 2026-12-04:

- vg reads a PR's standing: `vg pr status` and `vg pr ci`, merged in vg#42.
- Clanky reminds a UI PR that shows no screenshot. That is slack-automation#572, merged and released.
- `deploy` reads each service's commit endpoint from the `live` rows in `checks.json`. winhere-pim was added the same day.
- The Clanky title-tag note was dropped (owner, 2026-12-04). Only `pr-claude-testbed` declares required tags. gcc's default `[noslack]` is for PRs an agent opens, and Clanky cannot tell those apart.

## Notes / followups

- 2026-12-04, later the same day: the command line was brought up to `conventions/cli-tui-standard.md` (version 0.2.0). Help fits a screen, each command has its own page, listings take `--json` and `--plain`, an unknown flag exits 2, and every status carries a `next:` command. A PR can be left out (this branch's) or given as a bare number. An unreadable GitHub now exits 4, not 2, because 2 is kept for a mistyped command; nothing outside the tool read that code. The test file holds 91 checks.

- The review round limit is 6 in `pr-review-gate.py` and in its docstring (owner, 2026-12-03).
- A self-set answer of "optional" or "not-worth-it" counts as answered. FINDINGS_ANSWERED never passes the merge gate without the owner's recorded words, which closes that hole at merge time.

---
brief: gcc-gh is the one place gcc asks where a pull request stands and holds git and GitHub actions to the answer. One table of checks, each with a level you can change.
triggers:
  - tool:gcc-gh
  - tool:gh
  - topic:pr-status
  - topic:merge-gate
  - phrase:"is this PR clear"
  - phrase:"can I merge"
related:
  - rules/git.md
  - rules/read-the-comments-on-a-pr-you-raised.md
  - conventions/pr-screenshots.md
  - features/agent-policy.md
  - features/clanky-host.md
tier: 2
category: features
updated: 2026-12-04
stale_after_days: 120
---

# gcc-gh: where a pull request stands, and what gcc holds it to

Before gcc-gh, every hook read GitHub its own way, and "the review is clean" could mean a review nobody finished. gcc-gh gives one answer per pull request, and the hooks that guard a merge read that same answer.

The command is `~/.claude/scripts/gcc-gh/gcc-gh`. It needs only `gh`. Where Clanky reviews a repo, it reads Clanky's markers. Elsewhere it reads GitHub's own review decision. The agent calls the same verbs either way.

## Ask where a PR stands

```bash
gcc-gh status winhere-pim#113          # or owner/repo#N, or a PR URL
gcc-gh status winhere-pim#113 --json
```

It prints one word for the PR's current head, then the review, checks and merge readings behind it.

| Word | Meaning | Exit |
|---|---|---|
| `CLEAR` | Reviewed clean on this head, checks green, mergeable | 0 |
| `FINDINGS_ANSWERED` | Every finding has a recorded answer. The owner decides whether that is enough | 3 |
| `FINDINGS_OPEN` | A finding has no answer, or its answer is a promise to fix later | 1 |
| `PAST_CAP` | Findings are open after the review round limit. Put them to the owner, start no new round | 1 |
| `NO_VERDICT` | A review exists but no model judged this head, or the clean pass is not from a claude model | 1 |
| `STALE_HEAD` | The review is of an older commit | 1 |
| `NO_REVIEW` | Nobody has reviewed it | 1 |
| `CHECKS_RED`, `CHECKS_RUNNING` | A check failed, or one is still running | 1 |
| `CONFLICT`, `BEHIND_BASE` | It conflicts with its base, or is behind it | 1 |
| `BLOCKED` | A branch rule, an unresolved review thread or commits not yet pushed stop it | 1 |
| `DRAFT`, `NOT_OPEN` | A draft, or already merged or closed | 1 |

Exit 2 means GitHub could not be read. That is never a word, so a failed read cannot pass as clean.

Say the word as it is printed. "No findings" is true only when the word is `CLEAR`.

## The merge gate

A `gh pr merge` is refused unless both hold:

- The PR's word is `CLEAR`.
- The repo is one an agent may merge. For `versable-git` that list is in `checks.json` under `agent_may_merge`. Repos in an org with no list are not restricted.

When the owner says to merge anyway, record their words and run the merge again:

```bash
gcc-gh allow merge winhere-pim#113 --because "merge it, the last finding is a nit"
```

That lets the PR's current head through for 30 minutes and puts the owner's words in the note the merge runs with. A new push needs a new go-ahead.

## The table of checks

`gcc-gh checks` prints it. It lives in `~/.claude/scripts/gcc-gh/checks.json`, one row per check.

| Field | Holds |
|---|---|
| `id` | The check's name, `moment.what` |
| `moment` | When it runs: commit, push, pr, merge |
| `level` | `off`, `nudge` (says it, the call runs) or `block` (the call is refused) |
| `what` | One sentence a person can read |
| `escape` | How to get past it with a stated reason |

To change how strict a check is, change its `level`. The hook reads the file on every call, so no restart is needed. To silence everything, `touch ~/.claude/.no-gcc-gh`.

## One hook, one answer

`gcc-gh hook` is the only registration in `settings.json` for these checks. On a tool call it runs every row of the table that fits, in order, and answers once.

- Several refusals come back as one numbered list, so the agent fixes them all in one go.
- Notes from checks that only remind are kept beside the refusals.
- A check that rewrites the call (the title tags) hands the rewritten call to the checks after it.
- A script that crashes says nothing, as it would if it were registered by itself.

The four checks on text bound for GitHub run this way today: `pr.title_tags`, `gh.attribution`, `gh.prose` and `pr.screenshots`. Their scripts, tests and mute files are unchanged.

To run one check from a script or a CI step, without running the command:

```bash
gcc-gh check gh.prose -- gh pr create --body-file body.md
```

It exits 0 on a pass and 1 on a refusal, and prints the reason.

## Adding a check

Write a script that speaks as any PreToolUse hook does (exit 2 with words on stderr, or a JSON deny, or `additionalContext`), give it a test, and add a row to `checks.json` with `run`, `tools`, `when` and a `level`. Nothing in `settings.json` changes.

## What it reuses

The review half is read by `scripts/hooks/pr-review-gate.py`, which already parses Clanky's comment and keeps the ledger of answers. gcc-gh imports it, so there is one parser and one ledger. That gate still does the waiting and the wake-up after a push.

Branch rules, unresolved review threads and commits not yet pushed are read by `scripts/pr/ready-to-merge.py`. gcc-gh takes its blockers as the `rules` reading. Run that script directly for its full row-by-row report.

## Tests

```bash
bash ~/.claude/scripts/gcc-gh/gcc-gh.test.sh
```

GitHub is a stand-in script there, so the tests need no network.

## Not built yet

These are planned and do not exist:

- The verbs `ci`, `review`, `deploy` and `tidy`.
- The commit and push hooks as rows of the table. They are still registered on their own.
- Checks for destructive git commands, the Actions budget, a local review before opening a PR, and worktree placement.
- A Switchboard group that shows the table. Until then, edit `checks.json`.
- vg and Clanky as providers behind the same verbs.

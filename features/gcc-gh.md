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

The command is `gcc-gh`, on the PATH through a symlink in `~/.local/bin` to `~/.claude/scripts/gcc-gh/gcc-gh`. It needs only `gh`, and `gh` itself is never banned: use it freely for anything gcc-gh does not cover.

Reach for gcc-gh in these cases:

| You are about to | Run instead |
|---|---|
| Say whether a PR is clean, reviewed or ready | `gcc-gh status <pr>` and say its word |
| Run `gh pr checks`, `gh run view` or `gh run list` to see what failed | `gcc-gh ci <pr>` |
| Read Clanky's comment for findings, or answer one | `gcc-gh review <pr>` |
| Say something is deployed or live | `gcc-gh deploy <repo or pr>` |
| Merge | `gh pr merge` as usual; the gate checks it |

When an agent uses raw `gh` for the first three or for deployments, a note names the gcc-gh verb, once a session for each kind of call. The `gh` call still runs. Where Clanky reviews a repo, it reads Clanky's markers. Elsewhere it reads GitHub's own review decision. The agent calls the same verbs either way.

## Ask where a PR stands

```bash
gcc-gh status                          # the PR of the branch checked out here
gcc-gh status 113                      # PR 113 of this folder's repo
gcc-gh status winhere-pim#113 --json   # or owner/repo#N, or a PR URL
gcc-gh status 112 113 114              # several at once; the exit code is the worst
```

It prints one word for the PR's current head, the review, checks and merge readings behind it, and a `next:` line with the command that moves the PR on. Run that command next; there is nothing to work out. In `--json` the same line is `.next`.

| Word | Meaning | Exit |
|---|---|---|
| `CLEAR` | Reviewed clean on this head, checks green, mergeable | 0 |
| `FINDINGS_ANSWERED` | Every finding has a recorded answer. The owner decides whether that is enough | 3 |
| `FINDINGS_OPEN` | A finding has no answer, or its answer is a promise to fix later | 1 |
| `PAST_CAP` | Findings are open after the review round limit. Put them to the owner, start no new round | 1 |
| `NO_VERDICT` | A review exists but no model judged this head, or the clean pass is not from a claude model | 1 |
| `STALE_HEAD` | The review is of an older commit | 1 |
| `REVIEW_PAUSED` | No review will start by itself for this head: reviews are paused on the PR, or its title opts out. Start one | 1 |
| `REVIEW_HELD` | Clanky ran out of Claude usage. Wait for the reset; start a review then if none has begun | 1 |
| `REVIEW_RUNNING` | Clanky is writing a review now. Wait for it; starting another only doubles the run | 1 |
| `MERGE_UNKNOWN` | GitHub has not worked out yet whether it merges, as happens just after a push. Ask again | 1 |
| `NO_REVIEW` | Nobody has reviewed it | 1 |
| `CHECKS_RED`, `CHECKS_RUNNING` | A check failed, or one is still running | 1 |
| `CONFLICT`, `BEHIND_BASE` | It conflicts with its base, or is behind it | 1 |
| `BLOCKED` | A branch rule, an unresolved review thread or commits not yet pushed stop it | 1 |
| `DRAFT`, `NOT_OPEN` | A draft, or already merged or closed | 1 |

Exit 4 means GitHub could not be read. That is never a word, so a failed read cannot pass as clean. Exit 2 means the command was typed wrong, and the message names the usage line.

Say the word as it is printed. "No findings" is true only when the word is `CLEAR`.

## Waiting without holding a turn

A review takes minutes and a main agent that sits in `review wait` pays for every one of them. Start the watch in the background and carry on:

```
gcc-gh watch vg#42 slack-automation#572        # Bash with run_in_background, or the Monitor tool
gcc-gh watch 114 --json --limit 20             # one JSON line per change, for a monitor
```

A PR with no review of its head (`NO_REVIEW`, `STALE_HEAD`) counts as moving for the watch's first 10 minutes, the time a bot that reviews on push takes to start. After that the watch exits: nobody started a review, and waiting on it only cost time.

Before pushing, run the checks CI would run, on the Mac: `gcc-gh preflight` (or `--list` to see what runs and what is skipped, and why). A red check found here costs a minute; found in CI it costs a push, a CI run and a watch.

The harness wakes the session when the watch exits. A Fable or Opus main never waits in the foreground, and hands review rounds that are small fixes to a Sonnet seat (`rules/contain-subagent-token-sprawl.md`). The check `wait.foreground` refuses a foreground `review wait`, `ci --wait`, `gh pr checks --watch` or `gh run watch` from such a session; the same call with `run_in_background` passes.

## The other verbs

| Verb | What it tells you | Exit |
|---|---|---|
| `gcc-gh ci <pr>` | Which checks failed, with the last lines of each failed job's log, and what is still running. In versable-git it adds the Actions budget left | 0 green, 1 red, 3 running |
| `gcc-gh watch <pr> ...` | Follows one or more PRs from the background. Prints a line each time a word changes and exits when each PR needs someone, or after 45 minutes. This is how an agent waits | as `status` |
| `gcc-gh preflight [dir]` | Runs the repo's pull-request CI checks on this Mac, in order, stopping at the first failure. Installs, audits, deploys and steps that need CI's variables or secrets are skipped, with the reason | 0 pass or none, 1 failed |
| `gcc-gh ci <pr> --wait` | The same as `ci`, after waiting up to 8 minutes for running checks. It holds the turn, so it is for a person at a terminal | as above |
| `gcc-gh review <pr>` | The review word and each finding with its answer | as `status` |
| `gcc-gh review <pr> answer "1=fixed:why"` | Records an answer to a finding | 0 |
| `gcc-gh review <pr> wait` | Waits for the review of the current head. It holds the turn, so it is for a person at a terminal | 0 |
| `gcc-gh review <pr> start` | Prints the command that would start a review. Add `--go` to start it, since a review costs model usage | 0 |
| `gcc-gh deploy <repo or pr>` | The latest deployment GitHub lists per environment. For a merged PR, whether its merge commit is one of them | 0 |
| `gcc-gh tidy [dir]` | Extra worktrees and branches whose remote branch is gone. It only lists them | 0 |

`deploy` asks each running environment which commit it serves, then GitHub's deployment list. For a merged PR it prints `DEPLOYED` with the environments that carry the merge commit, `NOT_YET` when every environment was read and none does, and `UNKNOWN` when one could not be read or the repo has no row. The endpoints are the `live` rows of `scripts/gcc-gh/checks.json`, one per environment, and today cover speedway, walmart-mvp and slack-automation. Add a row for a repo once it exposes its commit. For a versable-git repo it adds the environment map from `scripts/versable/envs.py`.

Where a repo has no review bot, `review start` says how to ask a person. The other verbs behave the same with or without Clanky.

## Help, pipes and errors

The command follows `conventions/cli-tui-standard.md`:

- `gcc-gh help` fits a screen. `gcc-gh help <command>` or `gcc-gh <command> -h` gives that command's flags, exit codes and examples. `gcc-gh examples` shows worked commands.
- `status`, `ci`, `review`, `deploy`, `tidy` and `checks` take `--json` (one object, for `jq`) and `--plain` (the same lines, never coloured). Colour appears only at a terminal.
- Data goes to stdout and notes go to stderr, so a pipe gets the data alone.
- An unknown flag stops the command with exit 2. A failure is one sentence that says what failed and what to try, never a traceback. Set `GCC_GH_DEBUG=1` to see the trace of an unexpected one.
- Every call to GitHub or another program has a deadline.

## The merge gate

A `gh pr merge` is refused unless both hold:

- The PR's word is `CLEAR`.
- The repo is one an agent may merge. For `versable-git` that list is in `checks.json` under `agent_may_merge`. Repos in an org with no list are not restricted.

When the owner says to merge anyway, record their words and run the merge again:

```bash
gcc-gh allow merge winhere-pim#113 --because "merge it, the last finding is a nit"
```

That lets the PR's current head through for 30 minutes and puts the owner's words in the note the merge runs with. A new push needs a new go-ahead.

A broad go ("merge all if checks fine") counts. It stops counting for a repo once the owner says something later and narrower about that repo, such as "have a PR for extractor ready": `allow` then refuses and quotes those words. If they do not cover this merge, add `--still "<why>"`.

Codex seats go through the same gate, by `scripts/gcc-gh/merge-only.sh` in their own hook list.

## The table of checks

`gcc-gh checks` prints it. It lives in `~/.claude/scripts/gcc-gh/checks.json`, one row per check.

| Field | Holds |
|---|---|
| `id` | The check's name, `moment.what` |
| `moment` | When it runs: commit, push, pr, merge |
| `label` | The switch's name in Switchboard |
| `level` | The starting level: `off`, `nudge` (says it, the call runs) or `block` (the check's own verdict stands) |
| `what` | One sentence a person can read |
| `escape` | How to get past it with a stated reason |

## Changing a level

Each check has a switch in Switchboard, in the group "Git and PRs", with the values off, nudge and block. It can be set for one repo or for everything. The switch is named `gh.` plus the check's id with underscores, so `pr.screenshots` is `gh.pr_screenshots`. Only the owner can change it, from the menu bar or their own terminal:

```bash
bash ~/.claude/scripts/pol/pol.sh set gh.tidy_destructive_git block
bash ~/.claude/scripts/pol/pol.sh set gh.pr_local_review off --project ~/Code/Versable/vg
```

The `level` in `checks.json` is only the starting value, used until the owner sets the switch. `gcc-gh checks` shows the level in force in the current directory and marks the ones the owner set.

Two checks have no switch of their own, because existing Switchboard keys already decide them: `commit.owner_repo` follows `git.commit`, and `push.main` follows `git.push` and `git.push_main`.

After adding or renaming a row, run `gcc-gh registry --write` so Switchboard shows it. The hook reads the table and the policy on every call, so no restart is needed. To silence everything, `touch ~/.claude/.no-gcc-gh`.

## One hook, one answer

`gcc-gh hook` is the only registration in `settings.json` for these checks. On a tool call it runs every row of the table that fits, in order, and answers once.

- Several refusals come back as one numbered list, so the agent fixes them all in one go.
- Notes from checks that only remind are kept beside the refusals.
- A check that rewrites the call (the title tags) hands the rewritten call to the checks after it.
- A script that crashes says nothing, as it would if it were registered by itself.

Every git and GitHub check runs this way. The scripts that existed before keep their tests, wording and mute files.

| Moment | Checks |
|---|---|
| commit | `commit.owner_repo`, `commit.no_ai_signature`, `commit.index`, `commit.add_list` |
| push | `push.main`, `push.actions_budget` |
| pr | `pr.local_review`, `pr.title_tags`, `gh.attribution`, `gh.prose`, `pr.screenshots` |
| merge | `merge.verdict`, `merge.who` |
| tidy | `tidy.destructive_git`, `tidy.worktree_place` |
| read | `use.gcc_gh` (the pointer described above) |

Four of these are new and start at `nudge`, so they say their piece and the call runs: `push.actions_budget`, `pr.local_review`, `tidy.destructive_git` and `tidy.worktree_place`. They live in `scripts/gcc-gh/rules.py`. Raise one to `block` in `checks.json` once it has earned it.

To run one check from a script or a CI step, without running the command:

```bash
gcc-gh check gh.prose -- gh pr create --body-file body.md
```

It exits 0 on a pass and 1 on a refusal, and prints the reason.

## Adding a check

Write a script that speaks as any PreToolUse hook does (exit 2 with words on stderr, or a JSON deny, or `additionalContext`), give it a test, and add a row to `checks.json` with `label`, `run`, `tools`, `when` and a `level`. Then run `gcc-gh registry --write`. Nothing in `settings.json` changes.

## What it reuses

The review half is read by `scripts/hooks/pr-review-gate.py`, which already parses Clanky's comment and keeps the ledger of answers. gcc-gh imports it, so there is one parser and one ledger. That gate still does the waiting and the wake-up after a push.

The word itself is worked out by `scripts/gcc-gh/prstand.py`, which runs no command and reads no file. vg carries the same file as `plugins/_prstand.py` and uses it for `vg pr status`, so a teammate without the gcc gets the same word. Change both copies together. A test compares them.

Branch rules, unresolved review threads and commits not yet pushed are read by `scripts/pr/ready-to-merge.py`. gcc-gh takes its blockers as the `rules` reading. Run that script directly for its full row-by-row report.

## Tests

```bash
bash ~/.claude/scripts/gcc-gh/gcc-gh.test.sh
```

GitHub is a stand-in script there, so the tests need no network.

## Not built yet

These are planned and do not exist:

- `live` rows for winhere-pim, enhancement-product and data-extraction. Each needs an endpoint that returns its commit.
- The title and screenshot checks in Clanky's CI. vg has the standing word (`vg pr status`).

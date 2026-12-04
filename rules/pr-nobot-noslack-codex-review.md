---
brief: Before gh pr create, start from the title pr-title.py writes (edit it only where it misleads) and review the branch locally with a cheap codex seat, posting its verdict as the agent comment; the [noslack] [nobot] tags are a per-repo call
triggers:
  - phrase:"open a PR"
  - phrase:"pull request"
  - phrase:"gh pr create"
  - topic:pr
  - topic:code-review
  - tool:gh
related:
  - rules/read-the-comments-on-a-pr-you-raised.md
  - rules/git.md
paths:
  # autoload opt-out (prime-demotion-0901, owner D1a + card agreed, 2026-09-01):
  # disclosed on demand, not always-on. Gist stays in rules/00-index.md; binds at `gh pr create`; a creation-moment nudge hook is proposed in the backlog.
  # Sentinel below never matches a real file. Revert by deleting this paths: block.
  - "zz-on-demand--never-autoloads"
tier: 2
category: rules
updated: 2026-12-03
stale_after_days: 180
---

# Agent-raised PRs: [nobot] [noslack] in the title, codex review locally

Owner ruling 2026-08-20, durable: bot and Slack noise from agent-raised PRs
costs real money and attention (the pr workflow burned 628 Actions minutes in
August 2026 and the org hit its spending cap), and an agent can buy the same
review locally for near nothing.

## The rule

1. **The tags are a per-repo call** (owner, 2026-10-21). A repo whose own
   rules name the tags follows them: slack-automation's PRs carry both, because
   its volume would crowd out the PRs elsewhere that need the rich review. In
   a repo with no stated rule, `[noslack]` goes on an agent's working PR, and
   `[nobot]` goes on when the PR would not gain from a bot review (a mechanical
   change, a docs tidy, a chain of small PRs). A PR that would gain from one
   goes without `[nobot]`. The owner strips or adds tags when they disagree.
2. **Before opening the PR, run a cheap local review** with
   `review-lane.py review --lane codex --repo <dir> --range origin/<base>...HEAD`,
   run in the background. It reads the full diff against the base and writes
   findings with file:line to a file. Not the `codex:codex-rescue` agent type:
   its one Bash call ends at the 2-minute default while a review takes 3 to 6
   minutes, so it returns nothing (2026-12-04).
3. **Act on the findings first**, then open the PR and post the verdict as an
   agent comment (the ci-kit `agent-comment.cjs` shape where the repo has it,
   a plain comment elsewhere), so the review is on the record where the bot's
   would have been.
4. `read-the-comments-on-a-pr-you-raised.md` still binds for comments humans
   or bots leave anyway; the tags remove the default noise, not the duty to
   answer what lands.
5. **Start from the standard title, then edit it if you need to** (owner,
   2026-12-03). Before `gh pr create`, run
   `python3 ~/.claude/scripts/pr-title/pr-title.py -C <checkout>` and use the
   title it prints, changed only where it misleads. It writes from the raw
   commits and diff, a second model checks it, and it writes better titles than
   the main agent does. Tags are your call. If you skip this step,
   `scripts/hooks/guard-pr-title-tags.sh` refuses the first `gh pr create` for
   that branch head and shows the tool's title. The next run takes whatever
   title you pass, and adds a note when it differs from the tool's, so you say
   why in your reply. When the branch is checked out nowhere, the hook says the
   step was skipped.

## Diagnostic signal

You are typing `gh pr create` without having checked the repo's own tag rule,
or no local review ran on the branch. Stop; review, decide the tags, then open.

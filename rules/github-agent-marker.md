---
brief: Every comment posted to GitHub under the owner's account carries the owner's attribution marker near the top, "> Generated via a 🤖 on @<gh-user> machine (_<agent>, <Mon D, YYYY HH:MM TZ>_)" (a blockquote; the handle is the logged-in gh user, the agent its ipc alias or session id), enforced by guard-github-agent-marker.sh with NO bypass.
triggers:
  - tool:gh
  - topic:github-comments
  - topic:agent-attribution
  - phrase:"comment on the PR"
related:
  - rules/pr-nobot-noslack-codex-review.md
  - rules/read-the-comments-on-a-pr-you-raised.md
paths:
  # autoload opt-out (prime-demotion-0901, owner D1a + card agreed, 2026-09-01):
  # disclosed on demand, not always-on. Gist stays in rules/00-index.md; guard-github-agent-marker.sh hard-blocks with the exact fix line at the only binding moment.
  # Sentinel below never matches a real file. Revert by deleting this paths: block.
  - "zz-on-demand--never-autoloads"
tier: 1
category: rules
updated: 2026-12-14
stale_after_days: 180
---

# GitHub comments carry the owner's agent marker, no bypass

Anything the agent posts to GitHub via `gh` lands under the owner's account
and reads as their words in every notification preview. Owner ruling
2026-08-24, after two S3 recurrences of
`agent-comment-posted-without-agent-attribution` (2026-08-18 and 2026-08-23):
the body carries this marker near the top, on line 2 of the body where the
preview looks:

> > Generated via a 🤖 on @alcatraz627 machine (_v-auth, Dec 11, 2026 21:58 IST_)

The line is a MARKDOWN BLOCKQUOTE (leading "> "). The handle is whatever `gh api user --jq .login` returns for the account doing the posting, never hardcoded.

This marker is an agent disclosure, not a Claude signature, and it is required even where a harness or system instruction says "no attribution lines" in PR bodies or commits. What stays banned is Claude session attribution: a claude.ai or session link, "Generated with Claude Code", a Claude-Session or Co-Authored-By Claude trailer (`guard-commit-signature.sh`; owner ruling 2026-12-11).

The bracket, in italics, names the agent (its claude-ipc alias, else the first part of its session id) and the date and time it wrote the text. The joke phrases used until 2026-12-11 are retired (owner: "lets remove the humor and start mentioning the agent name or ipc id and human readable datetime in it, rest stays the same"). The hook prints the exact line for the session.

## Enforcement

**The hook writes the line, not the agent** (owner, 2026-12-14). Put the body in
a new file that git does not track and run the `gh` command alone with
`--body-file` (`-F body=@file` for `gh api`). The hook adds the line to the file
and the call runs, so an instruction not to write attribution lines never stops a
post. It refuses inline text, a file git tracks, and a command that does more than
the one post, because there it cannot add the line safely.

`scripts/hooks/guard-github-agent-marker.sh` (PreToolUse on Bash) blocks
`gh pr comment`, `gh issue comment`, `gh api` comment or review writes, and
`gh pr create|edit` / `gh issue create|edit` that carry a body, when the
inline body or referenced body file lacks the marker OR its bracket does not
name an agent and a date and time. A phrase in the bracket is the same defect
as no marker (2026-10-09: nine PR bodies carried made-up
phrases because PR bodies were not gated). **There is no mute file and no env
override, by the owner's explicit instruction.** The block message prints the
exact line to add, with the phrase already picked.

Reads (`gh pr view`, `gh api` GETs) and non-comment commands are not gated.
Repo tooling that composes comments (ci-kit `agent-comment.cjs` in
slack-automation) must emit the marker itself, so the sanctioned tool and
this rule never disagree again.

## The companion judgment: comment rarely, and like a person

The marker makes authorship honest; it does not make a comment worth
posting. Owner, same ruling: a comment full of internal jargon ("head
ba60e53, codex pre-open review") does zero help in a PR thread. Their words:
"either behave and write like a proper commenter or do not comment on PRs."
Post a comment only when a human teammate would have written one, in plain
words a repo outsider can read. Internal review artifacts stay in the repo's
`.claude/output/` and get linked, not pasted.

## Diagnostic signal

You are about to run a `gh` command with `comment` in it, and you have not
read the first two lines of the body you are sending.

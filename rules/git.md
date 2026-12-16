---
brief: Frequent commits, public repos by default, .gitignore patterns, never push main without approval
triggers:
  - topic:git-commits
  - topic:github-repos
  - tool:git
  - tool:gh
related: []
tier: 1
category: rules
updated: 2026-09-18
stale_after_days: 90
---
# Git: commit cadence, push discipline, repo defaults

- Commit after each logical unit, before an area switch, before a risky op. Push every 2-3 commits. Cadence is timing, not authorization: a **protected repo** (`~/.claude/protected-repos.list` or `.claude/require-user-commit`) is USER-commit only; an unprotected one the agent commits in scope.
- **Never push to main without fresh approval.** guard-git-push.sh prints a nonce; print the owner `approve push <nonce>` once and keep working. Never AskUserQuestion for a push.
- `gh repo create --public` by default, **except the versable-git org: every repo there is private** (owner, 2026-08-21). A public repo there is also silently cut off from the org's private reusable CI workflows. `guard-repo-visibility.sh` blocks a public create there; audit with `gh repo list versable-git --visibility public`.
- Don't commit `.claude/wal.*`, `_*.claude.md`, locks, temp files.
- **No Claude signatures in any commit or PR body** (owner ruling). Subject under 72 chars, imperative, why over what.
- Before committing code: `/cleanup-comments --changed`; docs: `~/.claude/scripts/style/prose-lint.py`
- Review scope is the diff plus direct callers/callees; reports end with a Dispositions table.
- **Confirm every time, naming the target:** `reset --hard`, `push --force*`, `clean -f*`, `branch -D`, rebase of a pushed branch, `commit --amend` after push, filter-branch, `update-ref -d`, `gh repo delete`, `gh pr/issue close`.
- Where a PR stands is one word from `gcc-gh status <pr>` (CLEAR, FINDINGS_OPEN, NO_VERDICT…); say that word, never a softer one. Merges are held to it. Also `gcc-gh ci <pr>` for failed checks with their log, `review <pr>` for findings, `deploy <pr>` before saying live, `checks` for every check and its level. Plain `gh` stays fine for the rest. Guide: `features/gcc-gh.md`.
- Committing `~/.claude`: follow `~/.claude/COMMIT.md` (secret-scan before add, fetch and rebase-if-behind).

A halt under this rule needs a genuinely missing thing, information or authority not yet granted; holding both, act (`never-halt-on-authority-you-hold.md`).

Provenance, lived cases and the full reasoning: `~/.claude/rules-provenance/git.md`

---
name: feedback_pr-title-start-from-tool
description: Before opening a PR, generate the title with pr-title.py first and edit from there; never hand-roll it first
metadata:
  type: feedback
---

Before every `gh pr create`, run `python3 ~/.claude/scripts/pr-title/pr-title.py -C <checkout>` and start from the title it prints. Edit it if it misleads, then pass that as `--title`. Never write the title by hand first and let the hook swap it. The tags (`[noslack]`, `[preview]`, `[db]`, `[nobot]`) are the agent's call either way.

**Why:** the owner built and tested pr-title.py because it writes better, more compliant titles than the main agent does. It writes from the raw commits and diff, and a second model checks the result. On 2026-12-03 (winhere-pim #109 and #110) the agent hand-wrote both titles. The guard hook quietly replaced them and the agent accepted that without looking. The owner does not want to stop agents editing titles, only to make the tool's title their starting point (owner, 2026-12-03).

**How to apply:** run the tool, read its title, keep it or edit it with a reason, then open the PR. Since 2026-12-03, `guard-pr-title-tags.sh` enforces this. It refuses the first `gh pr create` for a branch head the tool never ran on, and shows the tool's title. After that it takes any title, and adds a note when it differs, so say why in the reply. The same rule file also requires a local codex review before opening the PR: `~/.claude/rules/pr-nobot-noslack-codex-review.md`. See [[feedback_clanky-local-trigger]].

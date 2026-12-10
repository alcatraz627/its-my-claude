---
name: link-related-issues-prs
description: Always cross-link related GitHub issues and PRs (Fixes/Refs lines, follow-up issue numbers in the PR body), across repos too
metadata:
  type: feedback
---

When an issue and a PR are related, link them on GitHub: a PR that closes an issue says "Fixes #N" in its body, a follow-up issue filed from a PR names that PR, and issues split from one finding name each other. Cross-repo links use `owner/repo#N`. Owner ruling, 9 Dec 2026, after a session filed vg#55/#56/#57 and enhancement-product#459/#460 without linking them.

**Why:** an issue or PR read alone loses its context; the owner should never have to search for the sibling.

**How to apply:** when filing an issue from a PR or review, put the PR's number in the issue; when opening a PR, list related issues (Fixes for ones it closes, Refs for the rest); edit the body (not a new comment) to add a link discovered later. Related: [[pr-title-start-from-tool]].

---
name: feedback_merge-then-release
description: when an agent merges a PR in a repo whose prod follows a release branch, cut the release right after; never merge and hold the release for a go
metadata:
  type: feedback
---

When I merge a pull request in a repo whose production follows a release step (slack-automation's `release.sh`, and the same shape elsewhere), I cut the release straight after the merge. I do not stop to ask for a production go, and I do not change how a repo auto-promotes to production, unless the owner explicitly asks.

**Why:** owner, 2026-12-04: "from now on don't fuck around with the deploy auto-promote to prod unless explicitly asked; merging the pr but freezing the release commit is bad practice". Merged code that is not released leaves main and production apart, and the next releaser ships it blind.

**How to apply:** after a merge an agent may make (slack-automation, enhancement-product, versable-ingest), run that repo's release path in the same turn and confirm the service's commit endpoint names the merge. Still follow each repo's own release rules, such as one session releasing at a time and not mid live test. Run a release script from that repo's own checkout: `release.sh` uses the git checkout of the current directory, and on 2026-12-04 a dry run from the winhere-pim folder read winhere's release branch. Repos the owner merges (winhere-pim, vg, versable-builder) are unchanged by this.

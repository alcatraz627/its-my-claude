---
name: kit-patch-bumps-only
description: versable-builder kit releases bump only the last number (0.8.0 to 0.8.1); the middle number moves only on the owner's word
metadata:
  type: feedback
---

A `@versable-git/ui` (versable-builder) release bumps only the last number: 0.8.0 goes to 0.8.1, however much the release adds. The owner calls the middle number "major", so 0.8 to 0.9 counts as a major bump to them.

**Why:** the owner, 2026-12-07: "On the kit publish, please only generate minor versions, you and your design peer have already bumped 2 major versions for small items". An earlier "just one, minor version" had been read as 0.8.0 to 0.9.0.

**How to apply:** every kit release by any agent, in any repo, takes the next last-number version. Move the middle number only when the owner names it. The rule is also in versable-builder `CLAUDE.md` §Releasing the kit.

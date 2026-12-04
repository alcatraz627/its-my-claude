---
name: feedback_check-bfb-comments-before-asking
description: before asking the owner to rule on a doc, read its bfb comment threads; the answers may already be there, unsubmitted to chat
metadata:
  type: feedback
---

Before I ask the owner to rule on anything in a doc (a design's "calls for the owner", a plan's open questions), I read that doc's comment threads in bfb (better-file-browser) first: `bfb-docs comments list <path>`. The owner often answers there, line by line, and only pastes the threads into chat later. After acting on a thread, I close it with `bfb-docs comments reply|done <path> <thread> "text"`.

**Why:** owner, 2026-12-04: "add to memory to check for bfb comments when asking for ruling on any doc". The kit date and time design had its rulings sitting in five bfb threads while I listed it as waiting on the owner.

**How to apply:** any time a reply would say "waiting on your ruling" about a file, run the comments command on that file first. Record each ruling in the doc it binds, then reply on its thread. Related: [[feedback_merge-then-release]].

---
name: feedback-home-is-the-one-index
description: Home at <device>:5000 (served by the csync agent) is the last index/hub page; new servers join it with an app file, never a new hub
metadata:
  type: feedback
---

Every page a device serves is listed on Home, `http://<device>:5000/` on the tailnet, which the csync agent serves on every device running it. A server joins by dropping `~/.config/csync/apps/<name>.json`. Owner, 2026-12-11: "ensure it is the last 'hub' page we make (unlike so many others that were coupled to something and got lost)".

**Why:** earlier hubs (kanban board, session hub index, the Pi's index page) were each tied to one app, and got lost when that app changed. Home lives in the agent, which every device already runs, so it outlives any one app.

**How to apply:** when a task wants a page that lists services, apps or pages, add app files instead. A real app with its own page is fine; another index of pages is not. Rule and file format: `~/.claude/features/dev-servers.md` "Home". Related: [[feedback_internal-tools-get-real-ui]].

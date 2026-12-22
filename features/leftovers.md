---
brief: "Big or temporary things an agent made (a bundle, a working copy, a backup) carry a date after which they may go and the project they belong to. Past the date, the next session in that project is asked once to check it."
triggers:
  - tool:leftovers.py
  - topic:leftovers
  - topic:worktree-cleanup
  - phrase:"[leftover]"
  - phrase:"git worktree add"
related: [features/debris-prune.md, features/notices.md, conventions/asset-management.md]
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 90
---

# Leftovers

An agent that makes something large or temporary knows what it is for. Six months later nobody does. So the maker writes that down with a generous date, and the gcc asks once the date passes.

## Note it when you make

- a git working copy that outlives your session
- a folder or file over about 200 MB
- a bundle, export or backup outside the project's own ignored folders

```bash
python3 ~/.claude/scripts/leftovers/leftovers.py add ~/docs-fleet-bundles --what "docs fleet output" --for 180d --project ~/Code/docs --agent docs-fleet
```

`--for` defaults to 90 days and `--project` to the current folder. Use a project that will still have sessions in it.

## If you hear a `[leftover]` line

1. Look inside. Compare anything that might exist only there with where it should live.
2. Still wanted: `leftovers.py keep PATH --for 90d`.
3. Not wanted: move it to the Trash, run `leftovers.py done PATH`, and tell the owner in one line. For a working copy, check it is merged and clean, then `git worktree prune`; keep the branch.

Each session is asked once per date, at its start or on the owner's next message, whether it is already running or comes back in a month. The tool deletes nothing.

Store: `~/.claude/state/leftovers.json`. `touch ~/.claude/.no-notices` hides these and the owner's messages. Tests: `python3 ~/.claude/scripts/leftovers/leftovers.test.py`

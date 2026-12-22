---
brief: Non-source files under assets/<type>/; asset.sh register; diagrams dual-saved; CWD=~/.claude double-nest hazard
triggers:
  - tool:asset.sh
  - topic:assets
  - topic:screenshots
  - topic:reports
related: [rules/shell.md]
tier: 2
category: conventions
updated: 2026-12-22
stale_after_days: 90
---

# Asset Management
Non-source files (screenshots, reports, PDFs, data exports) go in `~/.claude/assets/<type>/`, not the `~/.claude/` root.

## Preferred method

```bash
bash ~/.claude/assets/asset.sh register <file>
```

Handles naming + manifest registration.

## Acceptable fallback

Direct copy to the right subdirectory:
- Screenshots → `~/.claude/assets/images/`
- Reports → `~/.claude/assets/reports/`
- PDFs → `~/.claude/assets/docs/` (there is no `pdfs/` folder)
- Data exports → `~/.claude/assets/data/`

## Anything big or temporary gets a date

A working copy that outlives your session, a folder over about 200 MB, or a bundle outside the project is noted when you make it: `python3 ~/.claude/scripts/leftovers/leftovers.py add PATH --what "..." --for 180d --project DIR`. Past the date, a session in that project is asked to check it. Guide: `features/leftovers.md`

## Diagrams: dual-save

Always save to `~/.claude/assets/diagrams/` as the **canonical copy**. If the user wants a local project copy, write to both locations (global first, then copy to local). This ensures diagrams are discoverable across projects and survive project deletions.

## When CWD is `~/.claude` itself (MANDATORY)

Skill templates (e.g. `/create-report`) often use relative paths like `.claude/output/...` assuming CWD is a project root with a `.claude/` subdirectory. When CWD is `~/.claude` itself, these relative paths resolve to `~/.claude/.claude/...`, a broken double-nest.

**Never let a relative `.claude/…` output path resolve into `~/.claude/.claude/`.** The accident is the relative resolution, and the directory is fine: `~/.claude/.claude/` is this project's own project-scoped `.claude/` and legitimately holds `settings.local.json` and `worktrees/`. Redirect your *outputs*; leave the directory alone. (Cross-referenced in [`rules/shell.md`](../rules/shell.md) and [CLAUDE.md quick-rules](../CLAUDE.md), so watch for it whenever CWD is `~/.claude`.)

Correct targets when CWD is `~/.claude`:

| Skill default | Redirect to |
|---|---|
| `.claude/output/<report>/` | `~/.claude/assets/reports/<report>/` |
| `.claude/scratchpad/` | `~/.claude/scratchpad/` |
| `.claude/skills/` | `~/.claude/skills/` |
| any other `.claude/X` | `~/.claude/X` (drop the redundant prefix) |

A PreToolUse hook (`~/.claude/scripts/block-nested-claude.sh`) blocks the **write**, judging a Bash command against CWD rather than by matching command text. Reading, grepping, or testing that path is not blocked. If you see the rejection, use an absolute path under `~/.claude/assets/` or the appropriate root instead.

## Full reference

`~/.claude/skills/shared/asset-management.md`.

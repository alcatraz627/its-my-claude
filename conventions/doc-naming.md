---
brief: Point-in-time YYYYMMDD- prefix + session tag; living docs no datestamp; session-tag format rules
triggers:
  - topic:doc-naming
  - topic:file-naming
  - phrase:"session tag"
related: [features/context-retention.md]
tier: 1
category: conventions
updated: 2026-12-17
stale_after_days: 90
---

# Doc Naming
Naming and session-tagging rules for files Claude creates.

## Quick rules

- **Point-in-time files** (scratchpad plans, checkpoints, research): prefix with `YYYYMMDD-`, add session tag
- **Living docs** (WAL, runtime-notes, CLAUDE.md, SKILL.md, registries, the root indices, source code): no datestamp, no session tag (WAL/runtime-notes encode session identity in their headers)
- **Memory files** keep their type prefix (`user_`, `feedback_`, `project_`, `reference_`): no date, no session tag
- **A new Markdown doc a person will read says its kind** in front matter, one line such as `bfb-icon: plan` (or report, decision, review, checkpoint, guide; `bfb-docs icon` lists all 30). bfb shows it as the file's icon and colour. Leave existing files as they are. Not for memory files, skills or rules (owner, 2026-12-17)

## Session tag format

```html
<!-- sessions: fix-auth-3b@2026-03-31, add-chart-f1@2026-03-29 -->
```

Each entry has `id@date`. Update timestamp if >1 day stale. Remove entries >3 days old when touching the file.

## Examples

- Scratchpad plan written 2026-04-24, session `impr-cfg-7a`: `20260424-claude-md-restructure-plan.md` with session tag
- Report for same session: `~/.claude/assets/reports/20260424-claude-md-restructure/plan.md`
- Checkpoint file: `_20260424-impr-cfg-7a.claude.md` (root-level scratch uses underscore prefix)

## Full spec

See `~/.claude/skills/shared/doc-naming.md` for complete rules, edge cases, and rationale.

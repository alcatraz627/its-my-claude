---
brief: MCP server catalog (mcp-catalog.json); add-mcp skill; version pinning rules for npx servers
triggers:
  - tool:add-mcp
  - skill:add-mcp
  - topic:mcp-setup
  - mcp:mongodb
  - mcp:redis
  - mcp:postgres
  - mcp:vercel
related: []
tier: 2
category: features
updated: 2026-04-24
stale_after_days: 90
---

# Mcp Catalog
MCP server definitions live at `~/.claude/mcp-catalog.json`. Use the `add-mcp` skill to inject from the catalog, and **never configure from scratch**. Run `add-mcp --list` to see available servers.

## Catalog entries

`github`, `vercel`, `mongodb`, `mongodb-local`, `redis`, `redis-local`, `postgres`, `postgres-local`, `aws`, `render`, `svelte`, `vscode`, `file-tools`, `interactive-inputs`.

Check proactively when a project uses MongoDB, Redis, PostgreSQL or another cataloged service, and offer to inject it via `/add-mcp`.

## Version pinning (mandatory for npx servers)

Always pin package versions in `args` (e.g., `"mongodb-mcp-server@1.9.0"` not `"mongodb-mcp-server"`). Unpinned `npx -y` hits the npm registry on every startup to check for updates, adding 200-500ms per server.

When adding a new npx-based MCP server, **resolve the current version first and pin it.**

## Global `.mcp.json` scope

Empty since 2026-12-23. The one server every session loads is `file-tools` (user scope, `~/.claude.json`); playwright comes with its plugin. A server used less than its command does not earn a place: a month's count is in `assets/reports/20261223-mcp-audit/audit.md`, with the undo in `undo/undo.json` beside it. Database and hosting servers stay in the catalog and are injected per project with `add-mcp`.

## Dot-prefix rule

The active file is `~/.claude/.mcp.json` (dot-prefixed). Never create `mcp.json` (no dot), because it is silently ignored. See `~/.claude/skills/shared/mcp-config.md` for the full file reference.

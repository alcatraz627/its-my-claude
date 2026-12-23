---
brief: diy-mem shell history via hooks; MCP tools preferred over log-file reads; BG process tracking
triggers:
  - tool:shell-mem
  - topic:shell-history
  - topic:background-processes
related: []
tier: 2
category: features
updated: 2026-04-24
stale_after_days: 90
---

# Shell Memory
Shell command history is logged automatically via hooks. Use the script below, and **never read log files directly**.

## Access patterns

Each runs as `bash ~/.claude/scripts/shell-mem.sh <subcommand>`.

| Action | Subcommand |
|--------|------------|
| Recent commands | `shell-log-tail [N] [date]` |
| Search history | `shell-log-search <q> [scope]` |
| Background jobs still open | `shell-log-active` |
| Mark one done | `shell-log-mark-done <sid> <cmd>` |
| Clean up old logs | `shell-log-cleanup` |

## Log storage

`~/.claude/shell-logs/YYYY-MM-DD.md` holds one file per day. Files older than 2 months can be deleted.

## Auto-injection

Context is auto-injected only when active `[BG]` entries exist. You do not need to check manually. If the injection fires, it appears in your context.

## When to use

- User asks "what did I run earlier?": use `shell-log-tail` or `shell-log-search`
- User mentions a background process: use `shell-log-search`, then `shell-log-mark-done` when confirmed
- Starting work in a new project: check recent commands for context

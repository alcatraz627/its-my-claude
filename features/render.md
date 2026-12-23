---
brief: gcc-render, the one command for Render (services, deploys, logs, metrics, events, variables, any API call), and which of its calls need the owner's yes.
triggers:
  - tool:gcc-render
  - tool:render
  - topic:render
  - phrase:"render logs"
  - phrase:"render deploy"
related:
  - features/api-tokens.md
tier: 2
category: features
updated: 2026-12-23
stale_after_days: 180
---

# Render

`gcc-render` replaced the Render server on 2026-12-23. It hands every `render` command to that tool with the stored key, so no login is needed, and adds what that tool lacks. `gcc-render --help` lists its own verbs.

| The server's tool | Now |
|---|---|
| list_logs | `gcc-render logs -r ID --limit 100 -o text` (`--start`, `--text`, `--level`) |
| list_deploys, get_deploy | `gcc-render deploys list ID -o json` |
| list_services, get_service | `gcc-render services -o json`, `gcc-render api GET services/ID` |
| get_metrics | `gcc-render metrics ID cpu memory --hours 6` |
| list_events | `gcc-render events ID` |
| list_environment_variables | `gcc-render env ID` (names only) |
| update_environment_variables | `gcc-render env-set ID KEY`, the value on standard input |
| query_render_postgres | `gcc-render psql ID -c "SQL" -o text` |
| suspend_service, resume_service, trigger_deploy | `gcc-render suspend ID`, `resume ID`, `deploys create ID` |
| anything else | `gcc-render api METHOD PATH`, paths from https://api-docs.render.com |

A call that changes something, and any SQL, waits for the owner's yes on that one command. Switchboard's Render switch (`deploy.render`) can let them all through or refuse them all. The gate is `scripts/cli-gating/`.

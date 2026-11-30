---
migration: 0065
title: Retire llm-mini
session: kwarm-rca-3e@2026-11-30
status: complete
date: 2026-11-30
---

# Migration 0065: Retire llm-mini

## Why

The owner asked to retire llm-mini once it was clear the `lm` tool does not depend on it. `lm` runs `~/Code/local-models/bin/lm`, and no code in local-models reads llm-mini; only four planning docs there mention a deferred plan to fold `q` into it. llm-mini itself was already off PATH (its `~/.local/bin` links were gone), and no hook, schedule, MCP server or shell profile called it.

## What changes

| From | To |
|---|---|
| `scripts/llm-mini/` (core, CLI, engine, chat, hook, `mini.sh` shim) | `archive/20261130-sweep/llm-mini/llm-mini/` |
| `features/llm-mini.md` | `archive/20261130-sweep/llm-mini/llm-mini.md` |
| `skills-parked/mini/` | `archive/20261130-sweep/llm-mini/mini/` |
| `llm-mini.conf`, `llm-mini-state/`, `assets/mini-prompts/` (untracked) | `archive/20261130-sweep/llm-mini/` |
| zcmd entries `llm-mini` and `mini` | removed from the zcmd manifest |
| index rows in `LOOKUP.md`, `FOLDERS.md`, `scripts/README.md`; mentions in `rules/shell-reference.md`, `PORTABILITY.md`, `PLACEMENT.md`, `features/README.md`, `features/local-models.md`, `conventions/cli-help-design.md`, `scripts/atone-common.sh` | removed, or pointed at `lm` / `zcmd help` |

## What does NOT change

- `lm`, `q` and the rest of `~/Code/local-models`.
- The standalone repo `~/Code/Claude/llm-mini` is left as it is.

## Rollback

`git mv` the three tracked paths back from `archive/20261130-sweep/llm-mini/`, move the untracked ones back, and re-add the zcmd entries with `zcmd add`.

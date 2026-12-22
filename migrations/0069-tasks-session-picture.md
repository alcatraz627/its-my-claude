---
migration: 0069
title: /tasks shows the session picture; /recommend folded into it and parked
session: gcc-work@2026-12-22
status: complete
date: 2026-12-22
---

# Migration 0069: /tasks and /recommend

## Why

`/tasks` showed goal records, which most sessions never file, so it answered "what is left" with the wrong list or none. `/recommend` answered nearly the same question. The owner asked for one redone `/tasks`, with a small model to help and a place in the side pane.

## What changes

| From | To | Why |
|---|---|---|
| bare `/tasks` = the goal list | bare `/tasks` = `scripts/goals/session_status.py`, a Haiku read of the conversation and the task list | The conversation holds what was asked even when nobody filed it |
| the goal list | `/tasks all`, `now`, `left`, `doing`, `drift` | Still the view across sessions and projects |
| `skills/recommend/` | `skills-parked/recommend/` | Its tests for what may be asked are a part of `/tasks` |
| owner signal `status-ask`, and the reminder every 12 turns | `scripts/hooks/task-table-inject.sh` | One hook hears a status ask |
| the side pane's Tasks tab = the raw task rows | the session picture, with the rows as the fallback | |

## What does NOT change

- The goal record, `gs`, and every view.
- `logs/tasks-render-reactions.jsonl` still logs what the owner says after a status answer.

## Verification

- [x] `scripts/goals/tests/session_status.test.py` 14 passed, `views.test.sh` 88, `signals.test.py` 41
- [x] gcc-mods: 119 passed, `tsc` clean
- [x] The Tasks tab opened in a real terminal session: the task list at once, the picture within 30 seconds

## Indices updated

- [x] `MIGRATIONS.md`, `LOOKUP.md`, `FOLDERS.md`, `skills/00-index.md`, `skills-parked/INDEX.md`, `adapters/claude-app/`

## Rollback

Revert the commit. `/recommend` alone: move `skills-parked/recommend` back to `skills/` and run `scripts/skills-index.sh`.

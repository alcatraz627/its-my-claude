---
migration: 0068
title: Warden, two old idea lists and the second copy of every transcript retired; synced skills unpublished
session: gcc-work@2026-12-22
status: complete
date: 2026-12-22
---

# Migration 0068: warden, idea lists, second copies

## Why

The owner answered a page of cleanups. The warden had not run since 2 September but still had a command, a guide, a folder and a Switchboard row. Two idea lists had been replaced by proposals and the goal record. The transcript archive kept a full second copy of files Claude Code already keeps for a year, 35 GB on a disk that was 93% full. Anthropic's own skills were being published from this repo.

## What changes

| From | To | Why |
|---|---|---|
| `warden/`, `features/warden.md`, the `claude-warden` command | `archive/20261222-sweep/` | Nothing started it. Idle sessions are woken by `claude-ipc send --wake` and keep-warm now |
| `review/`, `scripts/measure/harness-usage.sh`, `scripts/session-mgmt/turnstate-active.sh` | the same folder | They only served the warden or finished studies |
| `improvement-ideas.md` | the same folder | A general lesson is a global memory (`memory/global/`); something to build is a proposal |
| `weekly-todos.md`, `scripts/weekly-todo.sh` | the same folder | The goal record holds open work; the list was last touched on 2 September |
| `archive/transcripts/`, a copy of every transcript | only the ones `projects/` no longer has or deletes within 30 days | See `scripts/archive-transcripts.sh` |
| `skills/synced/` tracked | ignored; the files stay on disk | They belong to Anthropic, and signing in brings them back |

Each move, with its undo: `assets/reports/20261222-overnight/sweep-log.md`.

## What does NOT change

- A session transcript is in `projects/`. Look in the archive only when it is not there.
- `scripts/cron/usage-gate.sh` stays: keep-warm uses it.
- Older versions of the synced skills stay in this repo's history.

## Verification

- [x] Every byte of each removed copy matched the start of its live file before it moved
- [x] `archive-transcripts.test.sh` 7 passed; the real job ran and left 522 transcripts, 407 MB
- [x] `validate-triggers.sh` 0 errors
- [ ] UNCONFIRMED: Switchboard's own Warden row; it hides once the folder is gone, and its code is asked to go

## Indices updated

- [x] `MIGRATIONS.md`, `LOOKUP.md`, `FOLDERS.md`, `NAMESPACE.md`, `PORTABILITY.md`, `conventions/gcc-hygiene.md`

## Rollback

Move the folder's contents back from `archive/20261222-sweep/`. The transcript copies are in the Trash as `transcript-second-copies-20261222` until it is emptied.

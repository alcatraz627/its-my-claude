---
migration: 0067
title: Root sweep, twelve finished scripts retired, and the writers that made the mess
session: gcc-work@2026-12-22
status: complete
date: 2026-12-22
---

# Migration 0067: root sweep and spent scripts

## Why

The `~/.claude` root and the home folder kept filling with leftovers: spend files per session, a second session log, stray checkpoints. A dozen scripts were for jobs that ran once in the summer or were switched off in October. The owner asked for the junk to go and for files that no longer belong to be moved or retired.

## What changes

| From | To | Why |
|---|---|---|
| `.seat-spend-*` in the root, never cleared | `state/seat-spend/`, cleared after 7 days by `startup/tasks/60-reap-session-state.sh` | Machine state goes in `state/` |
| `bak_1_statusline.conf`, `bak_2_statusline.conf` in the root | `backups/statusline/` | Same |
| `output/` (last used in May) | `assets/reports/`, same folder names | The redirect has pointed there for months |
| A second log at `.claude/wal.jsonl` under `~/.claude` | Its rows are in `wal.jsonl`; `pre-compact-checkpoint.sh` no longer writes there | Nobody read it |
| Checkpoints loose in the home folder, never swept | `debris-prune.py` sweeps that one level too | Its list of folders left home out |
| `40-archive-scratch-checkpoints.sh`, its job and its switched-off schedule | Gone; `debris-prune.py` does the same work and also repoints the checkpoint index | The old one left the pointers broken |
| Eleven one-shot or switched-off scripts under `scripts/` | Gone, in git history | Each job had ended and nothing called it |

Every single move, with its undo: `assets/reports/20261222-overnight/sweep-log.md`.

## What does NOT change

- Checkpoints less than 30 days old, and any file git tracks, stay where they are.
- `backups/.claude.json.backup.*` is Claude Code's own.
- The `.backlog-*` files stay in the root: i-dream reads them by path and would need a rebuild.

## Verification

- [x] `debris-prune.test.py` 13, `guard-seat-spend.test.py` 65, `gcc-daily.test.py` 22, all passing
- [x] The pre-compaction checkpoint run by hand writes to the global log
- [x] `60-reap-session-state.sh --dry-run` runs to the end
- [ ] UNCONFIRMED: the first monthly prune that sweeps the home folder (5 January 2027)

## Indices updated

- [x] `MIGRATIONS.md`, `FOLDERS.md`, `LOOKUP.md`, `conventions/gcc-hygiene.md`, `features/atone.md`, `features/model-tier-harness.md`
- [ ] `NAMESPACE.md`: no part added or retired

## Rollback

`git -C ~/.claude revert <this commit>` brings the scripts back. Untracked files are in the Trash until it is emptied.

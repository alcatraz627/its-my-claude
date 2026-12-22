# std::claude::migrations: Index

<!-- sessions: ns-plan-7f@2026-04-17, upgrade-phase12-7c@2026-04-17 -->

> Structural migrations to `~/.claude/`: renames, moves, restructures that could
> break references in memory files, scratchpad, skills, or CLAUDE.md pointers.
>
> **When to create a migration doc**: any path move, label rename, directory
> restructure, or major subsystem addition that changes an external reference.
> Small in-place edits don't need one.
>
> **Retrofits are OK.** If a structural change landed before the migration log
> existed, back-fill a doc so the index is the canonical source of truth.
>
> **When to read a migration doc**: you encounter a path or label that no longer
> resolves. Scan this index, then open the doc.

---

## Status legend

| Icon | Meaning |
|---|---|
| ✅ | Complete: all phases executed, no cleanup pending |
| 🔄 | In progress: some phases executed, more to come |
| ⏳ | Planned: doc exists, no phases executed yet |
| 💡 | Idea: captured here before committing to a doc |
| ❌ | Abandoned: doc retained as historical record |

---

## Numbering

Zero-padded 4-digit (`0001`, `0002`, `0042`). **Gaps are allowed.** **Never renumber once a doc is written.** Abandoned migrations keep their number; new ones always take the next unused integer.

**Exception for unwritten docs:** if a migration is only referenced (not yet written) and a higher priority migration claims its slot, renumbering the unwritten one is fine. Example: 0002 was originally "memory global-first"; when phase12 retrofit needed a number, memory moved to 0004 before 0002 had a doc.

---

## Index

| # | Title | Status | Opened | Last updated | Doc |
|---|---|---|---|---|---|
| 0001 | Introduce std::claude namespace system | ✅ | 2026-04-14 | 2026-04-17 | [0001-namespace-introduction.md](0001-namespace-introduction.md) |
| 0002 | Phase 1+2 upgrade (retrofit) | ✅ | 2026-04-17 | 2026-04-17 | [0002-phase12-upgrade-retrofit.md](0002-phase12-upgrade-retrofit.md) |
| 0003 | Add ::backups and ::improvement namespaces | ✅ | 2026-04-17 | 2026-04-17 | [0003-backups-improvement-namespaces.md](0003-backups-improvement-namespaces.md) |
| 0004 | Global memory tier | ✅ | 2026-04-17 | 2026-04-17 | [0004-memory-global-tier.md](0004-memory-global-tier.md) |
| 0005 | Add ::vision, ::network, ::widgets, ::todos namespaces | ✅ | 2026-04-17 | 2026-04-17 | [0005-vision-network-widgets-todos.md](0005-vision-network-widgets-todos.md) |
| 0006 | CLAUDE.md restructure (category × tier, ::rules/::features/::conventions) | ✅ | 2026-04-24 | 2026-04-24 | [0006-claude-md-restructure.md](0006-claude-md-restructure.md) |
| 0007 | Scripts folder cleanup + grouped subdirs | ✅ | 2026-04-24 | 2026-04-24 | [0007-scripts-cleanup.md](0007-scripts-cleanup.md) |
| 0008 | Symlink-cleanup for migration 0007 leftovers (15 top-level dupes → symlinks) | 🔄 | 2026-05-17 | 2026-05-17 | [0008-symlink-cleanup-mig0007.md](0008-symlink-cleanup-mig0007.md) |
| 0009 | Archive root scratch checkpoints (24 files → assets/checkpoints/YYYYMM/) | ✅ | 2026-05-17 | 2026-05-17 | [0009-archive-root-scratch-checkpoints.md](0009-archive-root-scratch-checkpoints.md) |
| 0010 | Unified /tmp/claude-* cleanup (was tab-only) | ✅ | 2026-05-17 | 2026-05-17 | [0010-unified-tmp-cleanup.md](0010-unified-tmp-cleanup.md) |
| 0011 | Defensive cleanup of empty session-env/ subdirs (632 removed) | ✅ | 2026-05-17 | 2026-05-17 | [0011-cleanup-empty-session-env.md](0011-cleanup-empty-session-env.md) |
| 0012 | Consolidate mistake-patterns/ into mistakes/ | ✅ | 2026-05-17 | 2026-05-17 | [0012-mistake-patterns-dir-cleanup.md](0012-mistake-patterns-dir-cleanup.md) |
| 0013 | Hook orchestrator (parallel) for SessionStart + Stop (21→2 settings blocks) | ✅ | 2026-05-17 | 2026-05-17 | [0013-hook-orchestrator-sessionstart-stop.md](0013-hook-orchestrator-sessionstart-stop.md) |
| 0014 | Rename diy-mem → shell-mem + dispatcher (back-compat symlink) | ✅ | 2026-05-17 | 2026-05-17 | [0014-diy-mem-to-shell-mem.md](0014-diy-mem-to-shell-mem.md) |
| 0015 | Introduce std::claude::magi namespace + /magi skill | ✅ | 2026-05-17 | 2026-05-17 | [0015-magi-namespace.md](0015-magi-namespace.md) |
| 0016 | Add selective CLI access gating (PreToolUse hook + cli-gating policy) | ✅ | 2026-05-21 | 2026-05-22 | [0016-cli-gating-hook.md](0016-cli-gating-hook.md) |
| 0017 | Repoint todo-sync at the Task tool + Stop-hook writeback & drift-block | ✅ | 2026-06-01 | 2026-06-01 | [0017-todo-sync-task-tool.md](0017-todo-sync-task-tool.md) |
| 0018 | Context-capture automation (PreCompact/SessionEnd enrichment + settings-write guard) | ✅ | 2026-06-05 | 2026-06-05 | [0018-context-capture-automation.md](0018-context-capture-automation.md) |
| 0019 | Fable-run gcc integration: verification enforcement (declared-ready + rg-replace hooks) + paste-ready canon | ✅ | 2026-06-15 | 2026-06-15 | [0019-fable-run-gcc-integration.md](0019-fable-run-gcc-integration.md) |
| 0020 | MAGI conformance gate: enforce full-mode voting at Phase-11 finalize (A1 voting gate + hygiene checks) | ✅ | 2026-06-17 | 2026-06-17 | [0020-magi-conformance-gate.md](0020-magi-conformance-gate.md) |
| 0021 | MAGI setup-independence: evidence partitioning + pre-dispatch gate (D1/D5/D-prereq) | ✅ | 2026-06-17 | 2026-06-17 | [0021-magi-setup-independence.md](0021-magi-setup-independence.md) |
| 0022 | Persona activation + efficacy logging: persona-log.sh, persona-suggest/persona-log-nudge hooks, dispatch wiring | ✅ | 2026-06-18 | 2026-06-18 | [0022-persona-activation-logging.md](0022-persona-activation-logging.md) |
| 0023 | Session-scoped /tmp jail: PreToolUse confine hook + run/ dir + tmp-jail CLI (off user-only) | ✅ | 2026-06-25 | 2026-06-25 | [0023-tmp-jail-session-confine.md](0023-tmp-jail-session-confine.md) |
| 0024 | Atone-recurrence-loop fixes: stakes tiering, events.jsonl +stakes/+juror_health, session counter, circuit breaker, stakes-gated hook blocks, efficacy metric | ✅ | 2026-06-25 | 2026-06-25 | [0024-atone-recurrence-loop-fixes.md](0024-atone-recurrence-loop-fixes.md) |
| 0025 | Event-ledger system bootstrap: spec, shared writer, proposals domain, alert layer (P0-P3) | ✅ | 2026-06-27 | 2026-07-02 | [0025-ledger-system-bootstrap.md](0025-ledger-system-bootstrap.md) |
| 0026 | Extend ::ledger facet with scheduler + hook-telemetry streams (history.jsonl, warn-events, hooks-feedback-domain) | ✅ | 2026-07-07 | 2026-07-07 | [0026-ledger-facet-telemetry-streams.md](0026-ledger-facet-telemetry-streams.md) |
| 0027 | Rules payload restructure: 3 merges (scheduling, pushback doctrine, model ceiling) + 5 sentinel-paths autoload demotions; ~42.9k → ~33.8k always-on tokens | ✅ | 2026-07-09 | 2026-07-09 | [0027-rules-payload-restructure.md](0027-rules-payload-restructure.md) |
| 0028 | Checkpoint pointer collision-preservation: `<slug>.<uuid8>.json` siblings + identity-checked resolve fallback | ✅ | 2026-07-10 | 2026-07-10 | [0028-checkpoint-pointer-collision-schema.md](0028-checkpoint-pointer-collision-schema.md) |
| 0029 | Three-tier port policy: ports.sh ledger + blocking guard + registry move | ✅ | 2026-07-10 | 2026-07-10 | [0029-three-tier-port-policy.md](0029-three-tier-port-policy.md) |
| 0031 | One proposal store, one gate, one decision surface | ✅ | 2026-07-11 | 2026-07-11 | [0031-one-proposal-store.md](0031-one-proposal-store.md) |
| 0032 | Resume Contract: Standing constraints + Standing caveats fields | ✅ | 2026-07-16 | 2026-07-16 | [0032-resume-contract-standing-constraints.md](0032-resume-contract-standing-constraints.md) |
| 0033 | style/ subsystem: thesaurus ledger, scope map, glossary activation | 🔄 | 2026-07-16 | 2026-07-16 | [0033-style-thesaurus-subsystem.md](0033-style-thesaurus-subsystem.md) |
| 0034 | readers-advocate critic persona + report/review/comment consumers | 🔄 | 2026-07-16 | 2026-07-16 | [0034-readers-advocate-critic-gate.md](0034-readers-advocate-critic-gate.md) |
| 0035 | async style watcher: Stop-hook stack, internal surfaces only | ✅ | 2026-07-16 | 2026-07-16 | [0035-style-watch-stack.md](0035-style-watch-stack.md) |
| 0036 | glossary vocabulary decay: hit ledger, pin tier, dormancy review | ✅ | 2026-07-16 | 2026-07-16 | [0036-glossary-decay-pin-tier.md](0036-glossary-decay-pin-tier.md) |
| 0037 | pr-review demoted from a global skill to a project skill | ✅ | 2026-07-23 | 2026-07-23 | [0037-pr-review-demoted-to-project-skill.md](0037-pr-review-demoted-to-project-skill.md) |
| 0038 | fable-as-sub-agent hard block lifted (sentinel-gated) | ✅ | 2026-07-23 | 2026-07-23 | [0038-fable-subagent-hard-block-lifted.md](0038-fable-subagent-hard-block-lifted.md) |
| 0039 | global git hooksPath: commit-msg trailer strip + chain wrappers | ✅ | 2026-07-28 | 2026-07-28 | [0039-global-git-hooks-commit-msg-strip.md](0039-global-git-hooks-commit-msg-strip.md) |
| 0040 | commit signature gate: hard block (git layer + PreToolUse guard, no-verify closed) | ✅ | 2026-07-28 | 2026-07-28 | [0040-commit-signature-hard-block.md](0040-commit-signature-hard-block.md) |
| 0041 | prose-quality write gate: em-dash/verdict-first/score blocked on Write+Edit of prose files | ✅ | 2026-07-28 | 2026-07-28 | [0041-prose-quality-write-gate.md](0041-prose-quality-write-gate.md) |
| 0042 | language gates extended: code-file string copy + PR bodies; coverage map | ✅ | 2026-07-28 | 2026-07-28 | [0042-universal-language-gates.md](0042-universal-language-gates.md) |
| 0043 | svc: idle lifecycle for pm2-managed services (stop after 12h idle, start on demand); launchd load waits on the owner | ✅ scripts live | 2026-08-06 | 2026-08-06 | [0043-svc-pm2-idle-lifecycle.md](0043-svc-pm2-idle-lifecycle.md) |
| 0044 | chat prose-smell gate enforced (PROSE_SMELL_ENFORCE=1 in settings env) + .json string copy gated | ✅ | 2026-08-08 | 2026-08-08 | [0044-chat-enforce-and-json-copy-gate.md](0044-chat-enforce-and-json-copy-gate.md) |
| 0045 | Callout dialect v2, checkpoint-pair integration, triage-0814 gates (retrofit) | ✅ | 2026-08-14 | 2026-08-14 | [0045-callout-v2-triage-0814-gates.md](0045-callout-v2-triage-0814-gates.md) |
| 0046 | Codex adapter, `adapters/` as a new top level | ✅ | 2026-08-14 | 2026-08-14 | [0046-codex-adapter.md](0046-codex-adapter.md) |
| 0047 | `user-invocable` spelling, skill-lint gate, skills stream joins the ledger family | ✅ | 2026-08-19 | 2026-08-19 | [0047-skill-field-rename-and-skill-ledger.md](0047-skill-field-rename-and-skill-ledger.md) |
| 0048 | skills-parked/ top level, callout ledger, coverage instruments | ✅ | 2026-08-20 | 2026-08-20 | [0048-coverage-build-parked-skills.md](0048-coverage-build-parked-skills.md) |
| 0049 | residue review + speculative-atone loop + decision-page wake | ✅ | 2026-08-20 | 2026-08-20 | [0049-residue-review-speculative-atone.md](0049-residue-review-speculative-atone.md) |
| 0050 | register-friction instrument (lede renderer, counter gate, weekly audit) | ✅ | 2026-08-20 | 2026-08-20 | [0050-register-friction-instrument.md](0050-register-friction-instrument.md) |
| 0051 | the warden (monitor session + beat scheduler + institution dir) | ✅ | 2026-08-21 | 2026-08-21 | [0051-warden.md](0051-warden.md) |
| 0052 | cron duty ledger + CronCreate process-scope convention | ✅ | 2026-08-21 | 2026-08-21 | [0052-cron-duty-ledger.md](0052-cron-duty-ledger.md) |
| 0053 | usage gate for autonomous institutions (warden + residue-review) | ✅ | 2026-08-21 | 2026-08-21 | [0053-usage-gate.md](0053-usage-gate.md) |
| 0054 | warden succession hardening + weekly review row | ✅ | 2026-08-21 | 2026-08-21 | [0054-warden-succession.md](0054-warden-succession.md) |
| 0055 | decision pages served by kanban; :5197 retired | ✅ | 2026-08-25 | 2026-08-25 | [0055-decision-pages-into-kanban.md](0055-decision-pages-into-kanban.md) |
| 0056 | 13 always-on rules demoted on-demand; testing+shell split core/catalog | ✅ | 2026-09-01 | 2026-09-01 | [0056-prime-demotion.md](0056-prime-demotion.md) |
| 0057 | live-session task pin moves out of `tasks/` into new top-level `tasks-pins/` | ✅ | 2026-09-04 | 2026-09-04 | [0057-task-pin-out-of-tasks-dir.md](0057-task-pin-out-of-tasks-dir.md) |
| 0058 | warden standing beat retired per owner ruling D1a (2026-09-02); on-demand judgment survives; revive runner unbuilt | ✅ | 2026-09-08 | 2026-09-08 | [0058-warden-beat-retired.md](0058-warden-beat-retired.md) |
| 0059 | task stores gain a `.goals` sidecar (direction, when) written by `task.sh goal`, drawn by /tasks; the row loader skips dotfiles | ✅ | 2026-09-08 | 2026-09-08 | [0059-task-store-goals-sidecar.md](0059-task-store-goals-sidecar.md) |
| 0060 | Codex adapter v2: `~/.codex/hooks.json` and `rules/gcc.rules` symlinked into the gcc, 10 skills linked at `~/.agents/skills`, gcc guards wrapped for Codex, `gcc` write path with an outbox hooks drain, claude-ipc identity `cx-<dir>-<id8>` | ✅ | 2026-09-10 | 2026-09-10 | [0060-codex-adapter-v2.md](0060-codex-adapter-v2.md) |
| 0062 | UI brief delivered by a PreToolUse hook on the first UI edit (`conventions/ui-brief.md`, `ui-brief-nudge.sh`), the internal-tools ruling moved to global memory, kit pages follow the OS theme | ✅ | 2026-11-03 | 2026-11-03 | [0062-ui-brief-delivery.md](0062-ui-brief-delivery.md) |
| 0063 | Ready-to-merge command and advisory note, UI pull request screenshot nudge, and the kit's favicon, icon sprite, plain buttons, tooltips and one theme switch | ✅ | 2026-11-03 | 2026-11-03 | [0063-merge-check-and-kit-icons.md](0063-merge-check-and-kit-icons.md) |
| 0064 | Root tidy: per-session state archived at login, one WAL (`wal.jsonl`), loose logs into `logs/` and `state/`, index entries checked at login and reported by the health check | ✅ | 2026-11-30 | 2026-11-30 | [0064-root-tidy-state-archive-one-wal.md](0064-root-tidy-state-archive-one-wal.md) |
| 0066 | gcc-gh: one word for where a pull request stands, a gate on `gh pr merge`, and one hook that runs the title, attribution, prose and screenshot checks from one table with a level each | ⏳ | 2026-12-04 | | [0066-gcc-gh-core.md](0066-gcc-gh-core.md) |
| 0067 | Root sweep: leftovers to the Trash, twelve finished scripts retired, and the writers that made the mess fixed | ✅ | 2026-12-22 | | [0067-root-sweep-and-spent-scripts.md](0067-root-sweep-and-spent-scripts.md) |
| 0068 | Warden, two old idea lists and the second copy of every transcript retired; Anthropic's synced skills no longer published | ✅ | 2026-12-22 | | [0068-warden-ideas-second-copies.md](0068-warden-ideas-second-copies.md) |
| 0069 | `/tasks` shows the session picture, read by a small model; `/recommend` folded into it and parked | ✅ | 2026-12-22 | | [0069-tasks-session-picture.md](0069-tasks-session-picture.md) |

---

## Planned / in the backlog

| # | Title | Notes |
|---|---|---|
| _(none currently)_ | | |

---

## How to recover from a stale reference

If a path in CLAUDE.md / a memory file / a scratchpad plan / a SKILL.md no longer resolves:

1. **Scan the index above** for migrations touching the stale path or its parent directory.
2. **Open the doc** and read its "Path moves" and "Files affected" tables.
3. If the migration status is ✅ or 🔄-past-the-relevant-phase, **update the reference in place** to the new path.
4. If the migration is ⏳ Planned, **leave the old reference** and add a note to the session WAL so it surfaces when the phase runs.
5. If no migration covers it, **grep for the old path globally**, delete dead references, and file a `::improvement::proposals` entry via `propose.sh`.

---

## Adding a new migration

1. Pick the next unused number (check both the Index and Planned tables).
2. Create `NNNN-slug.md` with sections: Summary, Why, Scope, Label changes, Path moves, Files affected, Phases, Recovery, Cross-references.
3. Add a row to the **Index** table above with status ⏳ (planned) or ✅ (retrofit).
4. When a phase lands, bump status and update the "Last updated" column.
5. Never delete rows. Abandoned migrations flip to ❌ and stay.

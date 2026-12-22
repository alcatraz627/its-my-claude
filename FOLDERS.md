# FOLDERS.md: Top-level folder index for `~/.claude/`

> Generated index of every top-level directory under `~/.claude/`. Companion to `LOOKUP.md` (address book), `NAMESPACE.md` (the fourteen words for the parts of the gcc), `PLACEMENT.md` (placement rules), `GLOSSARY.md` (terms).
>
> **Regenerate:** `bash ~/.claude/scripts/folders-index.sh` (rewrites in place; preserves the policy section above the marker; add `--stdout` to preview). Never redirect with `> FOLDERS.md`: the shell truncates the file before the script reads it, destroying the policy section.
>
> **Policy last reviewed:** 2026-07-04. The census at the bottom carries its own regeneration stamp.

---

## How to use this doc

1. **Adding a new file to `~/.claude/`?** Find the right folder below. If nothing fits, see `PLACEMENT.md`: likely a new sub-file under `rules/`/`features/`/`conventions/` rather than a new top-level folder.
2. **Cleaning up?** Anthropic-managed folders are off-limits: leave them alone. User folders have intent notes; respect them.
3. **Folder unfamiliar?** Check the **Intent** column. If empty, it's likely orphaned debris (file an entry in `improvement-ideas.md` rather than touching).

---

## Anthropic-managed (Claude Code runtime: DO NOT TOUCH)

These folders are created and maintained by Claude Code itself. Touching them risks corrupting session state, file-history snapshots, or telemetry.

| Folder | What's inside | Note |
|---|---|---|
| `agents/` | Agent definitions/state | Single file, rarely touched |
| `file-history/` | Per-session file snapshots (UUID-keyed) | Drives undo/external-edit detection. Large (~123 MB at 6 mo) but normal |
| `ide/` | Claude Code IDE integration state | |
| `plugins/` | Installed plugin marketplace data | ~1 GB: biggest single dir, normal |
| `projects/` | Per-session conversation transcripts (UUID-keyed jsonl) | ~790 MB: pruned by `scripts/startup/` (gzip at 6 mo, delete at 12 mo) |
| `session-env/` | Per-session env captures (UUID subdirs) | 880 subdirs, mostly empty: Anthropic cleanup expected |
| `sessions/` | Session metadata | |
| `tasks/` | TaskCreate/TaskList persistence (UUID-keyed) | |
| `teams/` | Agent-team state | |
| `telemetry/` | Anonymized usage metrics | |
| `daemon/` | Background-session daemon state: `roster.json` (supervisor pid, worker sessions, pty/rendezvous sockets), `dispatch/`, `attach-journal`, `control.key` | Owns the `bg` sessions `ListAgents` shows; sockets live under `/tmp/cc-daemon-<uid>/` |
| `jobs/` | Per-job `state.json` + `tmp/` keyed by an 8-char hash, plus `pins.json` | Harness job persistence; appeared 2026-09 |
| `chrome/` | `chrome-native-host`, a generated launcher for `claude --chrome-native-host` | Written by Claude Code's Chrome integration; do not edit |

**Plus root files:** `config.json`, `settings.local.json` (Anthropic-managed); session state files like `wal.jsonl`/`wal.md` are co-owned (Claude writes, user reads/edits).

---

## User-created: POLICY-BEARING (where new config lives)

These are placement targets governed by `PLACEMENT.md`. Each has its own `README.md` (or `CLAUDE.md`) for policy detail.

| Folder | Purpose | Add here when | Don't add when |
|---|---|---|---|
| `rules/` | Behavioral rules: what Claude MUST do | Process rule, mandate, hard guardrail | It's how a thing works (→ `features/`), or how output looks (→ `conventions/`) |
| `features/` | Tool/subsystem/integration docs | Documenting a script, MCP, hook system, integration | It's a rule about behavior (→ `rules/`) |
| `conventions/` | Output/authoring standards | HTML format, CLI help shape, file-naming | It's a behavioral rule (→ `rules/`) |
| `scripts/` | Executable shell/Python/JS scripts | Reusable script that >1 skill or human invokes | One-off (→ `/tmp`), or prototype only (→ `scratchpad/`) |
| `skills/` | `/skill-name` definitions | Skill graduates from prototype, broadly useful | Project-specific (→ project's `.claude/skills/`) |
| `hinters/` | UserPromptSubmit hook hints | Per-prompt nudge based on prompt text | Per-tool hook (→ `settings.json` + `scripts/`) |
| `migrations/` | Numbered migration records | Major structural change to `~/.claude/` | Reversible config tweak |

---

## User-created: DATA / RUNTIME

Owned by user-built systems. Names reference owning subsystem; safe to inspect.

| Folder | Owner system | Purpose |
|---|---|---|
| `affirm/` | `/affirm` skill | Event log of confirmed-good behaviors (mirror of atone, planned/partial) |
| `assets/` | Several (reports, screenshots, docs, checkpoints) | **Archival** outputs intended to survive sessions. See `conventions/asset-management.md` |
| `atone/` | `/atone` skill | Mistake event log (`events.jsonl` is kernel-locked); see `rules/corrections.md` |
| `atone-snapshots/` | atone | Periodic snapshots of events.jsonl for recovery |
| `backups/` | misc | Manual or scripted backups of single files (e.g., settings.json.pre-atone.bak) |
| `cache/` | misc | Short-lived cached lookups |
| `checkpoints/` | `/core-dump` + `/catchup` | Session-keyed checkpoint pointers + chronological `index.jsonl` for picker. Part of **checkpoints** in NAMESPACE.md |
| `assets/magi/<YYYYMMDD-HHMM-slug>/` | `/magi` skill | Per-task MAGI archive: voter prompts, proposals, votes, supervisor nomination, final artifact, meta.json. Part of **seats** in NAMESPACE.md; design doc 20260518-magi-design.md |
| `claudew/` | `claudew` CLI wrapper | Plugin source for the claude-wrapper CLI |
| `code/` | `scripts/README.md` (the named home for one-off reference code) | Reference notes and templates, not runtime: `ideas/` for one-off analysis code, `templates/`, `README.md` |
| `logs/` | misc | Hook/script logs (tab-title-emit.log, mistake-patterns-graduation.log) |
| `review-lane/` | `scripts/review-lane/review-lane.py` | Telemetry only: `telemetry.jsonl`, one row per recorded review (lane, found, confirmed, false positives). Gitignored because it names private repos |
| `state/` | hooks and session-start scripts (`scripts/hooks/ui-brief-nudge.sh`, `pr-review-gate.py`, `scripts/session-mgmt/resume-inject.sh`) | Once-per-session nudge markers and verdict files: `ui-brief-nudged/`, `ui-pr-screenshot-nudged/`, `resume-inject/`, `pr-review-gate/`, `mcp-discover-verdicts.json`. Safe to delete; the nudge fires again |
| `memory/` | auto-memory | Per-project + global memory entries (the auto-loaded MEMORY.md system) |
| `paste-cache/` | clipboard paste hook | Cached pastes from user prompts |
| `personas/` | `/persona` skill | Working-mode persona prompts plus `usage/` adoption log. Activation: `features/persona-activation.md` |
| `plans/` | misc | Multi-session plan files (`/core-dump` scratchpads, etc.) |
| `scratchpad/` | scratchpad MCP + global | **Prototype** scratch space: see `reference_scratchpad_system.md` memory entry |
| `shell-logs/` | shell-mem MCP | Bash command history (DIY mem system) |
| `shell-snapshots/` | shell-mem MCP | Periodic snapshots of shell history |
| `subconscious/` | (custom system) | 101 MB; under review: leave alone |
| `tools/` | `scripts/callout-gate/callout-gate.mjs` (parked, kept for reuse by owner ruling 2026-09-01) | `browser-test/`: playwright and its `node_modules`, the fallback the callout gate loads, plus a few page-check scripts |
| `topics/` | `/cogitate` skill | Topic-themed long-form notes |
| `widgets/` | statusline widget system | Widget definitions for the statusline (`features/tab-title.md` adjacent) |
| `*-domain/` (memory-, sessions-, proposals-, hooks-feedback-) | i-dream engine | Per-domain event streams feeding the i-dream reader. Each holds `events.jsonl` + `derived/` (session-start hinter `_tldr.txt` + `triggers.json`) + `dream/` (output of the dream pass, retired 2026-09-18; nothing new is written there) + a `.i-dream-domain.toml` manifest; extracted idempotently by `extract-events.sh` (`_seen.json` cursor). `proposals-domain/events.jsonl` symlinks to `proposals.jsonl` (fed by `propose.sh add`; the `gcc-signal-capture.sh` auto-stub hook was retired on 2026-11-30, see `scripts/hooks/retired/`). NOTE: `memory-domain/` (dream capture) is unrelated to `memory/` (auto-memory) despite the name |
| `i-dream/` | i-dream engine (source: `~/Code/Claude/i-dream`) | Runtime data for the dream engine: `daily/` digests (last written 2026-09-18), `derived/` cross-domain union (`*.union.*`), `domains/` manifests, `injections.jsonl` (session-start context). Sibling of `subconscious/` |
| `ledger/` | `scripts/ledger/` | Value-system + alerting layer: `goals.toml`, `detectors.toml`, `efficacy.toml`, `plug-events.jsonl`, `alerts.jsonl` |
| `pinned/` | `/pin-for-dream` | Insights pinned from a session (each also files a proposal, because no dream pass reads pins since 2026-09-18); `consolidate.sh` decays them after ~2 cycles |
| `scheduled/` | `gcc-schedule` / routines | Cron/launchd routine registry (`registry.json` + `history.jsonl`) that runs the domain consolidations, the i-dream reader jobs and the monthly audit card |
| `session-notes/` | `/workspace` + `/core-dump` + `/catchup` | Per-session workspace docs (`<session-id>.md`: Todos / Notes / Doc Links / Decisions); `_active.md` points to the current session |
| `adapters/` | `features/codex-adapter.md` | Adapter code for driving a non-Claude model seat (`codex/`) from this config, and `claude-app/`, the skills-only plugin for claude.ai chat that `.claude-plugin/marketplace.json` at the root lists |
| `archive/` | `scripts/archive-transcripts.sh` | Archived session transcripts plus `archive.log`; the cold tier for `projects/` JSONL that `/revive` no longer needs hot |
| `cron-duties/` | `scripts/cron/cron-duty.sh` | One JSON per recurring session-scoped duty (heartbeats, warden check-ins): stable slug, arming process, liveness verdict, so a resume does not re-arm a duty whose process is still alive |
| `deployq/` | `scripts/deployq/deployq.sh` + `worker.sh` | Deploy queue: `pending/` → `running/` → `done/`, with `reports/`. The worker is a cron duty |
| `git-hooks/` | `core.hooksPath` (mig 0039, 0040) | Global git hooks for every repo on the machine; `commit-msg` strips harness trailers, `guard-commit-signature.sh` is the hard block |
| `goals/` | `scripts/goal/goal.sh` | One JSON per session goal (`<session-uuid>.json`; `.cleared` suffix once disarmed). Read by the goal hinters and the Stop harness |
| `groups/` | `scripts/group/group.sh` | Per-group entity records (members, one goal, declared stores, authority line) per the 2026-08-26 IPC ruling; empty until a group is created |
| `kanban/` | `scripts/kanban/` server | Runtime data for the agent kanban: `registry.json`, `items.json`, `drafts.json`, `boards/`, `plans.jsonl`, rotated `.prev-*.bak` copies, plus review screenshots. Product code lives in `scripts/kanban/`; guide `features/kanban.md` |
| `review/` | `review/freshness.sh` | The lane-freshness detector: `registry.jsonl` maps each scheduled producer to its artifact and cadence; `freshness.sh` reads only mtimes and goes RED when a lane stops producing |
| `secrets/` | (owner) | Env files for audits and CI (`*.env`). Never read or print; gitignored |
| `session-state/` | `scripts/session-state/session-state.sh` | Per-session key/value state (`<sid>.json`, both full-uuid and 8-char forms); reaped at startup by `startup/tasks/60-reap-session-state.sh` |
| `skills-parked/` | mig 0048 | Skills taken off the roster but kept whole (32 as of 2026-11-23), with `INDEX.md` and `tags.tsv`. A parked skill is not invocable; citers must be swept when parking |
| `tasks-pins/` | `scripts/task-table/task-table.sh --pin` (mig 0057) | Per-session pin naming which task store `/tasks` renders, moved out of `tasks/` so the harness's store directory holds only stores |
| `auto-continue/` | `scripts/auto-continue.sh` + `hooks/auto-continue-stop.sh` | State for the auto-continue Stop hook; empty between runs |
| `dev-servers/` | `scripts/dev-servers/ports.sh` + `svc.sh` (mig 0029, 0043) | The port ledger (`port-registry.md`, `port-events.jsonl`) and the pm2 idle-lifecycle state (`svc-state.json`, `svc-events.jsonl`), plus `logs/`. Policy: `features/dev-servers.md` |
| `fiber-actions/` | fiber-snatcher (`features/fiber-snatcher.md`) | Per-run action bundles for React dev-app dispatches, hash-keyed |
| `guidance/` | guidance channel | `notes.md`: standing owner directives ("note this for the future"), surfaced relevance-gated by `hinters/06-guidance.sh` |
| `hooks/` | `scripts/hooks/warn-log.sh` (the **ledger** word) | Hook telemetry streams: `warn-events.jsonl` (advisory fires) and `feedback.jsonl` (hook feedback records). Hook SCRIPTS live in `scripts/hooks/`, not here |
| `run/` | `features/tmp-jail.md` | Runtime state for session-scoped confinement (`tmpjail/`); managed by `scripts/tmp-jail` and its guard/cleanup hooks |
| `style/` | `scripts/style/` (mig 0033, 0035; the **gates** word) | The prose-quality control plane: `thesaurus.jsonl`, `derived/` verdict ledgers, `friction-ledger.jsonl`, glossary hint tables, `sweep/`. Readers: `scripts/style/` |
| `warden/` | `warden/warden-beat.sh` + `ward-revive.sh` | The watcher lane's runtime: `PROMPT.md`, `WATCH.md`, `ledger.jsonl`, `revive.jsonl`, `spend.jsonl`, `beat.log`, `state/`. Guide `features/warden.md` |
| `checkpoints-domain/` | i-dream domain feed, `checkpoints-domain/extract-events.py` | Session checkpoint summaries as an event stream: `events.jsonl`, `_seen.json`, `derived/`, `dream/` |
| `compact-gate/` | `scripts/session-mgmt/compact-gate.sh` | The compact gate's decision log (`events.jsonl`) |
| `handoffs/` | `scripts/schedule/handoff.sh` (`features/weekly-tags.md`) | Notes queued for the Tuesday gcc session: one file per tag in `tags/`, plus `history.jsonl` and the `.json` cards Switchboard reads |
| `keepwarm/` | `scripts/keepwarm/keepwarm.py` | One state file per session for keep-warm; the status line reads it too |
| `ledger-archive/` | `scripts/ledger/ledger-prune.py` (`scripts/ledger/ledger-retention.json`) | Gzipped monthly archives of old ledger lines, one folder per ledger, plus `_prune-log.jsonl`. Kept, never deleted |
| `mods/` | `features/gcc-mods.md` | Source of the gcc-mods mod (`gcc-mods/`: hooks, types, README) |
| `policy/` | `scripts/pol/` (`features/agent-policy.md`) | Switchboard's live `policy.json`, five numbered backups and `registry.json`. Only the owner writes it |
| `rules-provenance/` | `rules/` | The full reasoning and lived cases behind each rule, one file per rule |
| `seats/` | `scripts/seats/seat` | Sub-agent dispatch ledger: `dispatch.jsonl`, `refusals.jsonl`, and one `s-<id>.json` plus prompt per seat |
| `seats-domain/` | `scripts/seats/seat` (i-dream manifest, consolidation off) | Event stream of seats (role, model, outcome, caller feedback) |
| `skill-usage-domain/` | i-dream domain feed, `skill-usage-domain/extract-events.py` | Skill invocations per session, from `skills/usage/invocations.jsonl` |
| `usage5h/` | `scripts/usage/usage5h.py` (`features/usage-speedbumps.md`) | The 5-hour usage tracker: per-session lock files and `events.jsonl` |
| `zrecover/` | `scripts/zrecover/zrecover.py` (`features/zrecover.md`) | Session recovery state: `bundles/`, `screens/`, `wraps/`, `sessions.json`, `daemon.json`, `grants.json`, logs |

---

## Three-way placement: ephemeral vs archival vs prototype

A common decision when writing files inside `~/.claude/`:

| Where | Lifetime | Use for |
|---|---|---|
| `/tmp/` | Reboot | Truly throwaway. State, locks, scratch state for the current session. |
| `~/.claude/scratchpad/` | Months | Prototype scripts and notes that *might* be referenced again but aren't proven |
| `~/.claude/assets/` | Indefinite | Reports, screenshots, docs, checkpoints intended to survive long-term |

**Decision rule:** If you don't think you'll need it again, `/tmp`. If you *might* reference it but don't trust it yet, `scratchpad/`. If it's a finished artifact (a report, a doc, a record), `assets/`. Full policy: `conventions/asset-management.md`.

---

<!-- AUTO-GENERATED BELOW: regenerated by scripts/folders-index.sh; do not hand-edit -->

## Census (auto-generated 2026-12-22 06:20)

| Folder | Size | Files | Subdirs | Last touched |
|---|---|---|---|---|
| `adapters/` | 2.3M | 0 | 2 | 2026-12-22 |
| `affirm/` | 900K | 4 | 3 | 2026-12-17 |
| `agents/` | 16K | 3 | 0 | 2026-08-11 |
| `archive/` | 33G | 1 | 3 | 2026-12-22 |
| `assets/` | 3.9G | 4 | 20 | 2026-12-22 |
| `atone-snapshots/` | 1.1G | 1 | 33 | 2026-12-22 |
| `atone/` | 59M | 15 | 7 | 2026-12-22 |
| `auto-continue/` | 0B | 0 | 0 | empty |
| `backups/` | 2.7M | 5 | 1 | 2026-12-22 |
| `bridge-spawn/` | 12K | 0 | 1 | 2026-12-22 |
| `cache/` | 1.8M | 3 | 3 | 2026-12-22 |
| `cc-plugin-buddy/` | 4.0K | 1 | 0 | 2026-12-17 |
| `checkpoints-domain/` | 1.6M | 4 | 2 | 2026-12-21 |
| `checkpoints/` | 35M | 1960 | 5 | 2026-12-22 |
| `chrome/` | 4.0K | 1 | 0 | 2026-10-27 |
| `claudew/` | 152K | 10 | 3 | 2026-11-20 |
| `code/` | 44K | 2 | 2 | 2026-05-01 |
| `compact-gate/` | 1.1M | 1 | 0 | 2026-12-22 |
| `conventions/` | 528K | 43 | 1 | 2026-12-22 |
| `cron-duties/` | 64K | 16 | 0 | 2026-09-25 |
| `daemon/` | 16K | 2 | 2 | 2026-12-22 |
| `debug/` | 0B | 0 | 0 | empty |
| `deployq/` | 24K | 0 | 4 | 2026-08-27 |
| `dev-mods/` | 0B | 0 | 2 | empty |
| `dev-servers/` | 204K | 11 | 3 | 2026-12-22 |
| `facts/` | 2.9M | 0 | 5 | 2026-12-22 |
| `features/` | 620K | 63 | 1 | 2026-12-22 |
| `fiber-actions/` | 24K | 0 | 2 | 2026-07-04 |
| `file-history/` | 1.7G | 0 | 1132 | 2026-12-22 |
| `git-hooks/` | 44K | 11 | 0 | 2026-10-27 |
| `goals/` | 2.2M | 206 | 3 | 2026-12-22 |
| `groups/` | 0B | 0 | 0 | empty |
| `guidance/` | 4.0K | 1 | 0 | 2026-12-18 |
| `handoffs/` | 24K | 3 | 1 | 2026-12-22 |
| `hinters/` | 160K | 33 | 0 | 2026-12-22 |
| `hooks-feedback-domain/` | 324K | 3 | 2 | 2026-12-21 |
| `hooks/` | 14M | 4 | 0 | 2026-12-22 |
| `i-dream/` | 72M | 10 | 11 | 2026-12-22 |
| `ide/` | 0B | 0 | 0 | empty |
| `jobs/` | 412K | 2 | 7 | 2026-12-22 |
| `kanban/` | 6.2M | 71 | 2 | 2026-12-22 |
| `keepwarm/` | 5.2M | 899 | 1 | 2026-12-22 |
| `ledger-archive/` | 528K | 1 | 6 | 2026-10-15 |
| `ledger/` | 2.6M | 10 | 0 | 2026-12-22 |
| `logs/` | 65M | 54 | 3 | 2026-12-22 |
| `memory-domain/` | 212K | 5 | 2 | 2026-12-21 |
| `memory/` | 212K | 0 | 1 | 2026-12-22 |
| `migrations/` | 392K | 67 | 0 | 2026-12-04 |
| `mods/` | 4.0M | 0 | 4 | 2026-12-22 |
| `paste-cache/` | 1.7M | 300 | 0 | 2026-12-21 |
| `personas/` | 500K | 26 | 2 | 2026-12-22 |
| `pinned/` | 700K | 4 | 3 | 2026-12-21 |
| `plans/` | 72K | 2 | 1 | 2026-08-31 |
| `plugins/` | 283M | 7 | 6 | 2026-12-22 |
| `policy/` | 108K | 21 | 0 | 2026-12-22 |
| `projects/` | 35G | 1 | 272 | 2026-12-22 |
| `proposals-domain/` | 80K | 1 | 2 | 2026-12-21 |
| `review-lane/` | 1.3M | 2 | 1 | 2026-12-22 |
| `review/` | 8.0K | 2 | 0 | 2026-08-21 |
| `rm-guard/` | 20K | 0 | 1 | 2026-12-19 |
| `rules-provenance/` | 200K | 30 | 0 | 2026-12-18 |
| `rules/` | 376K | 68 | 0 | 2026-12-18 |
| `run/` | 0B | 0 | 1 | empty |
| `scheduled/` | 788K | 14 | 37 | 2026-12-22 |
| `scratchpad/` | 24M | 5 | 4 | 2026-12-15 |
| `scripts/` | 92M | 96 | 88 | 2026-12-22 |
| `seats-domain/` | 516K | 3 | 0 | 2026-12-22 |
| `seats/` | 5.8M | 899 | 1 | 2026-12-22 |
| `secrets/` | 4.0K | 1 | 0 | 2026-08-28 |
| `session-env/` | 1.6M | 0 | 399 | 2026-12-22 |
| `session-notes/` | 320K | 76 | 0 | 2026-12-18 |
| `session-state/` | 100K | 25 | 0 | 2026-12-08 |
| `sessions-domain/` | 7.1M | 12 | 4 | 2026-12-22 |
| `sessions/` | 104K | 26 | 0 | 2026-12-22 |
| `shell-logs/` | 136M | 255 | 0 | 2026-12-22 |
| `shell-snapshots/` | 5.8M | 40 | 0 | 2026-12-22 |
| `skill-usage-domain/` | 288K | 4 | 2 | 2026-12-21 |
| `skills-parked/` | 5.7M | 3 | 31 | 2026-12-17 |
| `skills/` | 96M | 8 | 93 | 2026-12-22 |
| `state/` | 17M | 3 | 10 | 2026-12-22 |
| `style/` | 173M | 822 | 2 | 2026-12-22 |
| `subconscious/` | 470M | 8 | 10 | 2026-12-22 |
| `tasks-pins/` | 672K | 168 | 0 | 2026-12-17 |
| `tasks/` | 84M | 10680 | 978 | 2026-12-22 |
| `teams/` | 408K | 0 | 63 | 2026-12-22 |
| `telemetry/` | 15M | 33 | 0 | 2026-12-22 |
| `tools/` | 14M | 0 | 1 | 2026-04-06 |
| `topics/` | 1.6M | 170 | 0 | 2026-12-19 |
| `uploads/` | 356K | 0 | 2 | 2026-12-12 |
| `usage5h/` | 508K | 754 | 1 | 2026-12-22 |
| `warden/` | 1.2M | 15 | 3 | 2026-12-16 |
| `widgets/` | 34M | 44 | 3 | 2026-12-22 |
| `zrecover/` | 50M | 6 | 4 | 2026-12-22 |

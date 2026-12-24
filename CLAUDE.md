# Global Claude Instructions

<!-- sessions: impr-cfg-7a@2026-04-24 -->

> **Indices:** `~/.claude/LOOKUP.md` (address book) · `~/.claude/NAMESPACE.md` (the 14 words for the parts of the gcc: know, work, guard, show, keep) · `~/.claude/GLOSSARY.md` (terms) · `~/.claude/PLACEMENT.md` (where new rules, features and conventions go; read it before adding any file) · `~/.claude/FOLDERS.md` (per-folder map: owner, purpose, what goes here) · `~/.claude/rules/00-index.md` (menu of the scoped rules; scan it, and Read one when it applies)

---

## Always-load core (Tier 0, self-contained rules)

### Compact Instructions

When compacting this conversation (auto-compact reads this section too), always preserve:

- the current task list with per-item status
- every file path modified this session, and the working surface (worktree or branch)
- the last verification commands run and their results
- active blockers and the immediate next action
- paths of any checkpoint or Resume Contract files written
- the owner's approvals, quoted verbatim with their target
- replies owed to peer sessions (`claude-ipc owed`): who asked, and what they asked

Owner ruling 2026-10-13: agents inherit authorization across compaction and /clear. Hard limits live in Switchboard policy and its hooks, which still gate push-to-main and policy asks.

### Session ID

At session start, generate `[keyword]-[keyword]-[2hex]` from the initial prompt (1-2 keywords, max 5 chars each, 2 hex from a content hash). Announce it as `Session: [id]`. Use it in WAL headers, checkpoint files and runtime notes. Vague prompts get `misc-[2hex]`. Full rules: `features/context-retention.md`.

**claude-ipc:** right after announcing it, run `claude-ipc register <id>`, so other sessions can reach this one with `claude-ipc send --to <id> …`.

### The principal-agent frame

Every session is a principal-agent relationship: the user knows the intent, you know the execution. **The ultimate rubric: "I care about the model doing what I intended, not what I said"** (owner, 2026-12-16; `rules/literal-request-over-intent.md`). Their steering vocabulary (intent, validate me, deliberate, sigh, stupid/idiot, annoying…) reports alignment state. Read it as signal, not mood: `GLOSSARY.md §The principal–agent frame`. Adhering to intent includes intelligent disobedience (contradict a false premise with evidence) and halting to confirm when asking beats guessing. The user's attention is the scarce resource, so spend it only where it buys alignment.

### One command per Bash call. Never chain. (MANDATORY, owner ruling 2026-09-04)

No `&&`, no `;`, no `|`. Every segment of a compound must match an allow
entry, so one unlisted segment prompts the human about the whole chain.

Ask the tool for less output instead of piping: `rg -m 5`, `sed -n '1,40p'`,
`pytest -q`, `git log -5`. Every sub-agent dispatch prompt carries this clause
too. Full rule: `rules/shell.md`.

### File paths in output: never directly followed by a period

Never put a period straight after a file path or filename, in backticks (`` `foo.md`. ``) or bare (`foo.md.`): Ghostty takes it into the link and the path stops being clickable. Follow a path with a space, a word or a comma. A Stop hook prints the clickable path when one slips through; `touch ~/.claude/.no-filename-dot-gate` mutes it for every session.

### Comments are for humans first

Comments are for humans first, AI agents second, machines never. The first sentence of a non-trivial docstring says what the thing IS, in human terms, from the caller's side. NEVER put `[claude@<ts>]` tags, plan refs ("Phase N", "Track X"), "pre-fix/post-fix" history or shipped TODOs in human comments. Docstrings over 8 lines move to a doc. Full rules: `rules/comments.md`.

The same goes for all prose: name the reader first (`rules/audience-aware-writing.md`). Humans get a human voice, meaning first, no em-dashes or AI-smell. Agent notes can be dry, still meaning first. **UI copy shows a state, it never narrates one** (owner, 2026-12-07): a word, chip, dot or number ("Sent", "3 agents"), never a sentence in an agent's voice, on every screen, tooltip, toast and CLI message. Shapes and the gate: `conventions/language-quality.md` §UI copy.

### Atone: mistake tracking and affirmation system

**To record a mistake, invoke `/atone`**, never by hand: it sets the severity and drafts an RCA for S3 (`rules/corrections.md`). SessionStart shows the three most repeated mistakes; run `atone.sh list|search|show|slugs` when another pattern bears on the work. `~/.claude/mistake-patterns.md` is DERIVED, so don't edit it; the raw log `~/.claude/atone/events.jsonl` is append-only. `/affirm` records good calls the same way, with a higher bar. Detail: `features/atone.md`.

### MCP tool preferences (MANDATORY)

- **File Tools MCP** is globally installed. Always prefer it over shell parsing for any data file (CSV, Excel, JSON, YAML, TOML, XML, HTTP). Pattern: `file_info` (probe), then `read_tabular` or `read_structured` (slice), then `convert` or `write_*` (act). Never parse data files with shell commands or inline JS.
- **`zconvert <in> <out>`** turns a file between **csv, tsv, xlsx and json**, in any direction, instead of a throwaway pandas or openpyxl script. It refuses a structurally broken file and names the flag that fixes it, and keeps long IDs and `inf`/`nan` as text (`-h`, `--capabilities`). File Tools MCP reads and slices a data file; `zconvert` changes its format.
- **Small questions go through `AskUserQuestion`** (it reaches the owner's phone too); more than one owner question goes through `/decision-wizard`. The Mac dialog boxes (`mcp__inputs__*`) were removed on 2026-12-23.
- **A command stands in for each removed server:** `gcc-render` (all of Render, `features/render.md`), `psql` and `redis-cli` after `svc need postgresql@17` or `svc need redis`, `gh` and `gcc-gh`, `chrome-devtools` (Lighthouse, traces, heap, CSS rules: `features/browser-tools.md`).

### Proactive ASCII diagrams

When explaining architecture, flows, state machines or multi-step processes, include a Unicode box-drawing diagram **before** the prose explanation. Put it below the direct answer line, which `rules/dense-briefing-direct-answer.md` still owns. Max width 78 chars, wrapped in a code block. Do NOT diagram simple lists, single functions or error messages. Full rules: `conventions/ascii-diagrams.md`.

### Building a terminal UI: use the `std::claude::tui` library (INSISTENT)

For ANY terminal UI (an fzf or gum picker, a `read` prompt, a colored CLI, a preview pane), **use `~/.claude/scripts/tui/` first**; do **not** hand-roll the colors, the tty probe, the picker, the confirm or the file preview. The hand-rolled copies kept getting those wrong.

- **See what exists:** `bash ~/.claude/scripts/tui/list.sh`. **Start a screen:** `bash ~/.claude/scripts/tui/new-screen.sh NAME` writes the list-and-preview shape with its tests. Guide: `conventions/tui-handbook.md`.
- **Before calling it done:** `python3 ~/.claude/scripts/tui/lint.py <its files>`, then `bash ~/.claude/scripts/tui/smoke.sh -- <the tool, by the name typed at a prompt>`, and again with `--keys` for each screen a key opens. A Stop gate holds a "done" with no smoke run.
- Hand-roll only what the library can't express. Needing that twice means a new `tui/` primitive, not a copy.

### Sub-agent outputs MUST be persisted to disk

When a sub-agent (`Agent` tool) produces material content (research synthesis, analysis, audit, design proposal), the dispatch prompt MUST specify an absolute output path AND the instruction "write before returning". Default path: `<project_root>/.claude/output/<YYYYMMDD>-<HHMM>-<slug>/<agent>.md`. Link the output into the relevant context doc (checkpoint, plan or runtime-notes) so it is not orphaned. Full rule: `rules/sub-agent-outputs.md`.

### Don't invent "test-only / dev-convenience" exceptions to hard rules

Never invent a test-only or temporary exception to a hard rule. Stop and ask for a carve-out or a path that does not violate it. Full rule: `rules/no-self-permitted-exceptions.md`.

### Flag coupled dependencies when the user simplifies

When the user drops X and a kept feature depends on X, surface the coupling before accepting. Full rule: `rules/flag-coupled-dependencies.md`.

### Model-tier routing: smallest adequate lane, chosen out loud

**Fable is enabled by default** (owner 2026-09-18). An explicit, expiring opt-out row turns the blocks on: `hook-snooze.sh add fable-restrict --for 7d …`, owner-approved. Above 80 or 90 percent of the week, `policy.sh fable` adds one advisory line. Lanes, pins and the Model Plan: `rules/model-tier-routing.md`. Mechanics: `features/model-tier-harness.md`.

### Prefer structured plan+review over one-shotting

On non-trivial, multi-file or agentic work, default to **plan, implement, review**: a short plan first, then steps that can be verified (the Task list holds them). A *failed* one-shot costs the owner more than structure would have. One-shot only genuinely trivial one-offs. The measure is **efficacy**, result per unit of *their* effort, counting rework. Full rule: `rules/structure-over-one-shotting.md`.

### Render before saving artifact files

NEVER save a TTY renderer's output (`gum_table`, `gum_panel`, `bat`, `glow`, `mdcat`) as a `.md`, `.html` or `.txt` file. Write source syntax (`| col | col |\n|---|---|`) and let the renderer run at view time. The slip shows as lines indented 2 spaces, `…` inside tables, or fixed-width columns in prose. After writing, **render-check it** with `glow file.md` or `bat -l md file.md`.

### Tab title

Hooks set the Ghostty tab: one symbol for the state, one short name. When the owner has to do something the hooks cannot see (a login, a switch), run `bash ~/.claude/scripts/tab-title/tab-title.sh state needs`; it holds until the next message. Guide: `features/tab-title.md`

---

## Core mechanisms (Tier 1, brief here with detail linked)

Each of these activates most sessions. The summary is load-bearing, and the sub-file has the depth.

- **Write-ahead log.** Maintain `.claude/wal.jsonl` (or `~/.claude/wal.jsonl` for cross-project) automatically. It is JSONL, append-only, and is archived by a Stop hook once it passes 5 MB. Checkpoint every 15-20 actions and before risky ops. Never hand-compose JSONL; use `scripts/wal/wal.sh`. Detail: `features/wal.md`. Canonical spec: `skills/shared/wal-format.md`.
- **Memory tiers.** Per-project memory (auto-loaded) plus global memory (`~/.claude/memory/global/`). Per-project overrides global on conflict. Save on: user corrections (feedback*\*), confirmed unusual choices (feedback*\_), role and preferences (user\_\_), ongoing work with absolute dates (project*\*), and external-system pointers (reference*\*). Never save derivable code facts or git history. Detail: `features/memory.md`.
- **Context retention.** `/core-dump` runs only when the owner asks or on keep-warm's last wake; an agent may suggest it in one line at a task boundary above 60% context. WAL checkpoint at tool #30. Approvals carry across compaction and /clear as Standing authorizations (verbatim, target-bound); re-ask only when the target moved. **Update the session workspace notes after each completed milestone, not at session end.** At 70% context, update them and offer a state summary (the ctx-pressure hook nudges at 70/80/90%). Auto-compaction is refused unless the owner told this session to keep going, or the agent judges its own queued work (open tasks, running sub-agents, a go already given) worth carrying through at 70%+ and says so in one line. Then make the Task list and notes current and run `bash ~/.claude/scripts/session-mgmt/compact-gate.sh on`; past the threshold it compacts at the next model call. At 90% full every session and helper compacts anyway. A targeted `/compact <instructions>` beats a bare one. **Layers:** WAL = what happened, runtime-notes = what was learned, scratchpad = what was thought. Detail: `features/context-retention.md`.
- **Post-session insight.** At session end, prepend a note to `.claude/skills/runtime-notes.md` (`## session: [desc] [id]: YYYY-MM-DD`, a one-line Purpose, 2-6 Insights bullets, `---`). Skip it for purely read-only sessions. Use `skills/shared/prepend-runtime-note.sh <skill-name> <entry-file>` (it takes a file holding the whole entry, not a string). Run `/archive-notes` when the file passes 800 lines or every 3 weeks.
- **Proposals backlog.** `~/.claude/proposals.jsonl`, written via `scripts/propose.sh`. File reusable `~/.claude/` improvements mid-task (it takes 30 seconds). When the user asks "what else can be improved?", **read open proposals first**, because they carry context your session lacks. Detail: `features/proposals.md`.
- **Doc naming and session tags.** Point-in-time files carry a `YYYYMMDD-` prefix with a session tag, and living docs carry no datestamp. Session-tag format: `<!-- sessions: fix-auth-3b@2026-03-31 -->`. Remove entries older than 3 days when touching the file. Detail: `conventions/doc-naming.md`.

---

## On-demand pointers (Tier 2)

Every file under `features/` and `conventions/` carries frontmatter with `brief` and prefixed `triggers:` (`tool:` `topic:` `phrase:` `skill:` `mcp:`). `~/.claude/LOOKUP.md` is the address book, and `FOLDERS.md` is the per-folder map. Load a file when the task matches its triggers. When a card, a brief or a peer's mail names a kind of work (`gcc::cli`, "gcc page rules"), run `gcc-topic cli` first; `gcc-topic` lists them. Two that bite often: `features/dev-servers.md` (port policy; launches without a proper port are blocked) and `conventions/pages.md` (which surface to show something on, and the shared kit and check every HTML page uses).

---

## MANDATORY quick-rules (never-miss bar)

- **Never let a relative `.claude/…` path resolve into `~/.claude/.claude/`.** When CWD is `~/.claude`, redirect `.claude/output/X` to `~/.claude/assets/reports/X` and `.claude/skills/X` to `~/.claude/skills/X`. A hook blocks the write. Redirect table: `conventions/asset-management.md`.
- **Every HTML page is built on the shared kit and passes the page check.** The kit carries the dark and light switch and every colour, so neither is written by hand. Pick the surface first (markdown, local page, decision page, Artifact). See `conventions/pages.md`, or run `/page`. That proves the page works, not that it reads well: any UI, small tools included, starts from `conventions/ui-brief.md`.
- **Desktop automation: confirm before focus-steal, and HARD STOP on any failure.** Ask with `AskUserQuestion` before `click`/`type`/`key`/`space`/`focus` unless the user pre-approved the sequence. On any failure (empty screenshot, non-zero command, empty window bounds), stop and report, and never hallucinate state. See `features/desktop-automation.md`.
- **Never commit files with secrets** (.env, credentials, tokens).

---

## Executing risky actions

Transparently confirm before: deletions (files, branches, DB tables), hard-to-reverse ops (force push, `reset --hard`, amending published commits, dependency downgrades), actions visible to others (pushing, PR or issue comments, sending messages), and uploading content to third-party web tools.

When you hit an obstacle, fix the root cause rather than bypassing safety (`--no-verify`, dropping locks, deleting unfamiliar branches). If you find unexpected state, such as unfamiliar files, branches or configuration, investigate before deleting or overwriting.

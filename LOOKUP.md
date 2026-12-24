# Global Config Lookup Index

> **Address book for all Claude global configuration.**
> Read this file when you need to find where a rule, convention, or reference lives.
> CLAUDE.md carries only essential always-on rules. Everything else lives in dedicated files below.
> When creating a new dedicated doc, add it here.

---

## How to use this index

1. **Session start**: CLAUDE.md is auto-loaded. It contains compact rules + pointers here.
2. **Need details?**: Scan the trigger column below. Read only the file(s) relevant to your task.
3. **Creating new config?**: Write a dedicated file, add a row to this index, reference it from CLAUDE.md if it's always-on.

---

## Configuration Files

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/CLAUDE.md` | Core always-on rules (testing, git, shell, session ID, WAL, context) | Every session (auto-loaded) |
| `~/.claude/LOOKUP.md` | This index: address book for all config files | Need to find where a rule lives, or adding new config |
| `~/.claude/PLACEMENT.md` | **Two-axis placement rule (category × tier) + trigger taxonomy + anti-patterns.** Determines where new rules/features/conventions go. [impr-cfg-7a@2026-04-24] | Adding any new config file; reviewing an existing file's placement; Phase B migration |
| `~/.claude/GLOSSARY.md` | Terminology reference for the GCC: abbreviations, namespace labels, concepts, file conventions | Encountering unfamiliar shorthand; adding new terms the user introduces |
| `~/.claude/FOLDERS.md` | **Per-folder index**: every top-level dir under `~/.claude/`, owner (Anthropic vs user), purpose, what-goes-here / what-doesn't. Auto-regen via `scripts/folders-index.sh`. | Adding a new top-level folder, cleaning up unknown dirs, deciding where data goes |
| `~/.claude/rules/00-index.md` | **Rules menu**: one line per scoped rule (name, when, gist), DERIVED from each rule's frontmatter via `scripts/rules-index.sh`; the always-on rules load in full and are only counted; `scoped` rules are not autoloaded, Read them when they apply | Deciding which behavioral rule applies; finding a rule by name; after adding/removing a rule |
| `*-domain/` + `i-dream/` `ledger/` `pinned/` `scheduled/` | **i-dream event-domain subsystem**: per-domain event capture (`events.jsonl`) to derived session-start hinters (`_tldr.txt` / `triggers.json`) to the i-dream reader (a daily recon and a weekly run; the nightly dream pass was retired 2026-09-18). Engine source `~/Code/Claude/i-dream`; per-dir owners in `FOLDERS.md`; `scheduled/registry.json` runs the reader jobs | Understanding session-start insight injection, the dream cycle, or where feedback events go |
| `~/.claude/memory/global/MEMORY.md` | Cross-project global memory tier index (24 feedback/user memories). A SessionStart hook injects this index into every session (the `[global memory]` block; 153 injections across 110 sessions in the 2026-11 agent-behavior audit). Read a listed file when its line applies | Any session that wants the cross-project defaults; per-project memory overrides it on conflict |
| `~/.claude/assets/reports/20260905-gcc-structure-map/MAP.md` | **Living GCC structure map** (v4, `/gcc-map --deep`, 2026-09-05): how content reaches an agent, the doc graph, ranked empirical-vs-claimed divergences, a critic's audit of the audit in `lenses/critic.md`, and a ten-sheet visual companion `map.html`. Its TL;DR carries the open high-severity findings: they are live items, not archive. v3 (2026-07-04) is the baseline it diffs against | Any structural question about `~/.claude`; before restructuring config; checking what the map already flagged |
| `~/.claude/assets/reports/20260930-repo-census/README.md` | **Repo census, dated 2026-09-30**: every repo in the versable-git org (47) and the alcatraz627 account (90) classified from commit, author and deploy evidence into product, client build, platform / internal service, internal tool, personal tool, MVP / POC, dormant and archived, with usage level, a one-line description and flagged judgment calls. `gather.py <owner>` refreshes it into a new dated folder | Any task that surveys, picks from, or describes the owner's repos; before re-gathering repo facts; check the date and refresh if it is stale |
| `~/.claude/settings.json` | Permissions, hooks, plugins, env vars, UI settings | Modifying hooks, permissions, or plugin config |
| `~/.claude/settings.local.json` | Local permission overrides (npm, git, skills, etc.) | Adding tool permissions for local dev |

## Rules, Features, Conventions

> Split out from `CLAUDE.md` in session `impr-cfg-7a@2026-04-24` (634-line → 122-line router). Every file carries YAML frontmatter with `brief`, `triggers` (prefixed `tool:`/`topic:`/`phrase:`/`skill:`/`mcp:`), `related`, `tier`, `category`, `updated`, `stale_after_days`. See `~/.claude/PLACEMENT.md` for the two-axis rule. Validate with `bash ~/.claude/scripts/validate-triggers.sh`.

### `rules/`: behavioral/process rules

| File | Brief | Primary triggers |
|------|-------|------------------|
| `rules/communication.md` | Terse protocol, scope control, state verification | `topic:terse-responses`, `topic:scope-control` |
| `rules/audience-aware-writing.md` | **scoped** (md/txt/README globs). Name the reader, meaning first, zero em-dashes, no Label:fragment rows or bold-spam, fresh reviewer for the final voice pass | `topic:docs-work`, `topic:voice`, `topic:ai-smell` |
| `rules/dense-briefing-direct-answer.md` | First line of a reply is the one thing the owner must decide or do; no "what I did" opener | `topic:status-report`, `topic:terse-responses` |
| `rules/absolute-paths-at-the-reader-boundary.md` | Paths in a reply are absolute on first mention | `topic:paths`, `topic:replies` |
| `rules/testing.md` | Test every non-trivial change; clean-slate; verify each change | `topic:testing`, `topic:verification` |
| `rules/shell.md` | Project-root-first grep, `trash` not `rm`, non-interactive flags | `topic:shell`, `tool:trash` |
| `rules/git.md` | Frequent commits, public by default, gitignore, no main push | `topic:git-commits`, `topic:github-repos` |
| `rules/machine-token-where-human-words-belong.md` | **scoped** (`paths:` UI/template globs). A machine value reaching a person's screen untranslated: a code, a raw scalar, a value's type, a sentinel shown as a name. The tell is a surface formatting SOME fields and passing the rest through | `topic:ui`, `topic:rendering`, `phrase:"object Object"` |
| `rules/corrections.md` | After-correction ritual: state mistake → invoke /atone → fix | `topic:user-corrections`, `phrase:"revert this"` |
| `rules/scheduling-discipline.md` | Cross-tool scheduling practice (`std::claude::schedule`): which scheduler for which job, --description required, naming, retire-after-fire, no-secrets-in-command, audit cadence, pause-vs-rm, AND the calendar-companion contract (every cron gets an `Automations` event; retire both together: absorbed cron-calendar-companion.md 2026-07-09) | `topic:scheduling`, `topic:cron`, `topic:launchd`, `tool:CronCreate`, `tool:gcc-schedule` |

### `features/`: tool/subsystem/integration docs

| File | Brief | Primary triggers |
|------|-------|------------------|
| `features/wal.md` | Write-ahead log format, kinds, checkpoint cadence | `tool:wal`, `skill:catchup` |
| `features/versable-envs.md` | versable-git only: each repo's staging and release branch, GCP project, deploy triggers and preview grants. Script: `scripts/versable/envs.py` | `topic:versable-envs`, `phrase:"staging env"`, `phrase:"preview env"` |
| `features/memory.md` | Per-project + global memory, cascade rules | `topic:memory`, `phrase:"remember that"` |
| `features/context-retention.md` | Session ID, core-dump/catchup, scratchpad, archive cadence | `skill:core-dump`, `skill:catchup`, `topic:session-id` |
| `features/debris-prune.md` | Monthly sweep of old checkpoints, handbacks, WALs and backups, and how to undo a run | `topic:debris`, `topic:checkpoint-archive` |
| `features/proposals.md` | Improvement backlog + self-feedback → canon lifecycle | `tool:propose.sh`, `topic:improvements` |
| `features/whatsapp-render.md` | WhatsApp export to a WhatsApp-style HTML reader (date rail, media, search, saved position), served to the phone over the tailnet. Script: `scripts/whatsapp-render/build_chat.py` | `topic:whatsapp`, `phrase:"_chat.txt"` |
| `features/mcp-catalog.md` | MCP server catalog + add-mcp + version pinning | `tool:add-mcp`, `topic:mcp-setup` |
| `features/kanban.md` | MOTHBALLED 2026-10-14 (read-only, data kept; decision pages stay live). The kanban board: a project's communication surface between the human and its agents across sessions and days. Independent of the Task tool, never a mirror of it; earned by project shape, not todo count | `topic:kanban`, `topic:board`, `skill:kanban` |
| `features/codex-adapter.md` | How Codex CLI runs under this gcc: rules routed via a generated `AGENTS.md`, skills/hooks/execpolicy rules symlinked, gcc guards wrapped, claude-ipc identity `cx-<dir>-<id8>`, and `adapters/codex/bin/gcc` as the one write path (outbox drained by Codex's hooks). Constraint ledger + `install.sh` keep-current procedure | `topic:codex`, `tool:codex`, `tool:codex-gcc`, `topic:adapters` |
| `features/atone.md` | atone+affirm system: mistake/compliment event logs, derived views, hinters | `tool:atone`, `tool:affirm`, `topic:mistake-tracking` |
| `features/hinter-pipeline.md` | UserPromptSubmit hints + autocorrect | `tool:hint-injector`, `skill:autocorrect` |
| `features/shared-library.md` | std::claude::shared Python + shell utilities | `tool:gum-tui.sh`, `topic:shared-utilities` |
| `features/plugins.md` | Disabled plugins registry + plugin-vs-skill | `topic:plugins`, `topic:skill-selection` |
| `features/desktop-automation.md` | macOS GUI: screencapture/osascript/cliclick | `tool:desktop.sh`, `topic:macos-windows` |
| `features/agent-policy.md` | The owner's agent policy: allow/block switches, choices and thresholds for what agents may do as the owner, global with per-repo overrides and timed flips; menu bar panel plus `pol.sh`, read live by hooks | `topic:agent-policy`, `tool:pol.sh`, `phrase:"agent policy"` |
| `features/appetite.md` | Appetite as one picture: leans, the sub-agent settings (model, team size, `ops.seat_effort`), the seat-mix planner `scripts/pol/seat-mix.py`, and how weekly pace, the 5-hour zones and keep-warm fit around them | `topic:appetite`, `topic:seat-mix`, `tool:seat-mix.py` |
| `HUMAN.md` | The owner's reading list: the few gcc docs a person acts on, grouped by task. Add a line when a new doc gives the owner a setting, a switch or a ruling | `topic:owner-docs`, `phrase:"what should I read"` |
| `features/leans.md` | The owner's leans: what they want more or less of when agents pick models and hand work over, heard at session start and after a change; advice, never a block | `topic:leans`, `tool:leans.py`, `phrase:"[leans]"` |
| `features/notices.md` | The owner's messages to every agent: saved ones each session hears once until they end, one-offs for sessions running now | `topic:owner-message`, `tool:notices.py`, `phrase:"[owner message]"` |
| `features/leftovers.md` | Big or temporary things an agent made, each with a date and a project; past the date a session there is asked to check it | `topic:leftovers`, `tool:leftovers.py`, `phrase:"[leftover]"` |
| `features/mac-apps/README.md` | Mac menu bar app guide set: start here. Index of setup, kit, windows, design, keyboard, motion, flair, perf, viz, copy, verify and recipes; per-app intent; the read-receipt rule | `topic:macos-menubar`, `topic:appkit`, `topic:swift-app`, `tool:claude-instances` |
| `features/mac-apps/kit.md` | ClaudeMacKit, the code the Mac apps share: the original is `~/Code/Claude/claude-mac-kit`, its reference `docs/parts.md` there. How an app takes it, what is not built yet | `tool:ClaudeMacKit`, `topic:swift-app`, `phrase:"design kit"` |
| `features/mac-apps/settings.md` | What every Mac app Settings window has: About page, live header card, size and appearance at the sidebar foot, previews; code, costs and checks | `topic:macos-settings`, `phrase:"settings window"`, `phrase:"about page"` |
| `features/mac-apps/widgets.md` | Desktop widgets (WidgetKit) without Xcode: cost, feeding, signing, drawing, proof, and the next ones to build | `topic:macos-widgets`, `phrase:"desktop widget"` |
| `features/macos-menubar-widget.md` | Moved: stub mapping the old section numbers to `features/mac-apps/` | `topic:macos-menubar` |
| `features/mac-app-ntfsutil.md` | NTFSUtil: NTFS read-write mounting app and CLI; anchored translucent panel, root helper | `tool:ntfsutil` |
| `features/mac-app-audio-doctor.md` | Audio Doctor: keeps sound on preferred devices; AnchoredPanel, hover card, Theme | `tool:audio-doctor` |
| `features/mac-app-xenon-doctor.md` | Xenon Doctor: gamepad chain with one-click repairs; self-update from releases | `tool:xenon-doctor` |
| `features/mac-app-sys-monitor.md` | sys-monitor: menu bar system monitor; two-tier sampling, panel-only store | `tool:sys-monitor` |
| `features/mac-app-switchboard.md` | Switchboard: the switches app and the template new Mac apps copy | `tool:switchboard` |
| `features/mac-app-i-dream.md` | i-dream: background signal reader and its menu bar widget | `tool:i-dream` |
| `features/hooks-tui-limits.md` | Hook TUI display limitation (alt-screen buffer) | `topic:hooks`, `topic:terminal-display` |
| `features/dev-servers.md` | Three-tier port policy (pinned, pm2 + 51xx, one-off 62xx with TTL), the `ports.sh` ledger, the svc idle reaper and the leak reaper (testing browsers, hung tests, stray pm2) | `tool:pm2`, `topic:dev-servers` |
| `features/ghostty-open.md` | How agents open a terminal: a tab in the owner's window, never a stray copy | `topic:ghostty` |
| `features/observed.md` | Where to file odd behaviour seen once and not explained | `tool:observed`, `topic:one-off-bug` |
| `features/keepwarm.md` | How keep-warm holds a session's cache and when it dumps | `topic:keep-warm` |
| `features/bfb-comments.md` | The owner's comments on markdown in bfb: answer them from any terminal with `bfb-docs comments` (inbox, reply, done, suggest); threads live in `<file>.md.bfb.json` | `tool:bfb-docs`, `topic:markdown-comments`, `phrase:"comment on md"`, `phrase:"review in bfb"` |
| `features/usage-weekpace.md` | Weekly pace: pressure on the weekly meter from an aim and a ramp, with a daily step, overnight hours, a burn rate and a 24-hour preview in Switchboard; agents ease off and make the call, nothing is blocked | `tool:weekpace.py`, `topic:weekly-limit`, `phrase:"pace line"` |
| `features/usage-speedbumps.md` | 5h usage window speed bumps for every agent and subagent (amber 80, red 90, brake 96), hibernation in place (warm pings, own wake after the reset), the gate on Claude Code's own reset resume, and `/catchup --from <alias\|sid>` manual takeover | `tool:usage5h.py`, `tool:resume-from.py`, `topic:usage-window`, `topic:hibernate` |
| `features/gcc-gh.md` | `gcc-gh status PR` gives one word for where a pull request stands (CLEAR, FINDINGS_OPEN, NO_VERDICT…); the merge gate and the table of git and GitHub checks with their levels | `tool:gcc-gh`, `topic:pr-status`, `topic:merge-gate` |
| `features/clanky-host.md` | `clanky-host FILE...` puts a screenshot on Clanky's file host and prints markdown that renders in a PR body, private repos included | `tool:clanky-host`, `topic:pr-screenshots` |
| `features/render.md` | `gcc-render`, the one command for Render: logs, deploys, metrics, events, variables and any API call; changes wait for the owner's yes | `tool:gcc-render`, `topic:render` |
| `features/browser-tools.md` | Which browser tool for what, and the `chrome-devtools` command for Lighthouse, traces, heap snapshots and CSS rules | `tool:chrome-devtools`, `topic:lighthouse` |
| `features/api-tokens.md` | API tokens live in the Keychain; agent shells strip them, `with-token NAME -- cmd` grants one per command, `token-set` stores a rotated one, and the leak scanner reports any token that reaches a transcript | `tool:with-token`, `topic:api-token`, `topic:secrets` |
| `features/zrecover.md` | Desktop-session safeguard: memory/CPU reaper with rules and grants, `zrecover run claude` screen capture, `zrecover restore` after a crash | `tool:zrecover`, `topic:memory-pressure`, `topic:crash-recovery` |
| `features/claudew.md` | Plugin-based claude CLI wrapper | `tool:claudew`, `topic:rate-limit-recovery` |
| `features/shell-memory.md` | shell-mem shell history + BG processes (renamed from diy-mem in mig 0014) | `tool:shell-mem`, `topic:shell-history` |
| `features/fiber-snatcher.md` | React/Next.js dev-app debugging daemon | `tool:fiber-snatcher`, `topic:react-debugging` |
| `features/tab-title.md` | The Ghostty tab: one symbol for the session's state, one short name; `tab-title.sh state needs` by hand | `tool:tab-title`, `topic:terminal-title` |
| `features/local-models.md` | Local-model CLI suite: q (quick LLM), imagine (image gen), see (VLM), lm / warm | `tool:lm`, `topic:local-models`, `topic:ollama` |
| `~/Code/local-models/docs/model-notes.md` + `docs/model-runs/` | Track record of off-lane model runs (non-Claude seats, Claude in a rare role); read before a model pick, file after one | `topic:model-tier`, `phrase:"which model"` |
| `features/tmp-jail.md` | Session-scoped /tmp write-jail; hook-gated, user-lifted only | `topic:tmp-jail`, `phrase:"only write to tmp"` |
| `features/session-plugs.md` | Registry of context-injecting + learning-capturing plugs across the session lifecycle | `skill:plugs`, `topic:session-lifecycle` |
| `features/persona-activation.md` | How personas get picked up + each usage logged for efficacy review | `topic:personas`, `topic:persona-activation` |
| `features/git-commands.md` | git + gh command cheatsheet: common ops, PR workflows, recovery | `topic:git-commands`, `topic:gh-cli` |
| `features/declared-ready-stop-hook.md` | Stop-hook that blocks a premature done/works/shipped claim when nothing ran | `topic:declared-ready`, `topic:stop-hook` |
| `features/env-access-convention-hook.md` | Env-access convention hook (DESIGN, not built): cache a project's env convention, nudge accesses | `tool:guard-env-access`, `topic:env-access` |
| `features/ci-oauth-token-minting.md` | Mint a Claude Code OAuth token for a different Anthropic account from a throwaway codespace, so the local login is never at risk; covers the CI auth model, the script and the traps | `tool:mint-ci-token.sh`, `topic:ci-auth`, `topic:claude-code-oauth-token` |
| `features/decision-pages.md` | Pre-answered HTML decision pages for a batch of owner verdicts, answered with one pasted string and served at `:5106/dp/<slug>/` | `tool:decision-page.sh`, `skill:decision-wizard`, `topic:decision-page` |
| `features/owner-signals.md` | Owner signals: the owner's words that mean something should be recorded now (a feedback list is recorded point by point, "what is left" gets one table, "going to bed" gets the to-dos first, "save this in gcc" gets a home and an index row), one data table, how to add a signal | `tool:owner-signals`, `topic:callouts`, `phrase:"owner signal"` |
| `features/s4s.md` | s4s, screen share slots: agents take turns with the screen, microphone, speakers, webcam, emulator and heavy load; what clashes, who counts as away, what a turn allows, how it ends | `tool:s4s`, `topic:screen-share-slots`, `phrase:"gcc:s4s"`, `phrase:"afk time"` |
| `features/launch-parties.md` | How to run a launch party for a new shared tool: a board topic, invites to every awake session, one sorted list to the builder, the result posted back | `phrase:"launch party"`, `topic:new-shared-tool`, `tool:claude-ipc` |
| `features/gcc-topic.md` | gcc topics: "gcc cli best practices" brings up the guides, reusable parts and checks for that kind of work, with one note at the end if no check ran; one table, `gcc-topic` prints it | `tool:gcc-topic`, `topic:gcc-topics`, `phrase:"gcc best practices"` |
| `features/gcc-mods.md` | The gcc-mods plugin: clickable paths, one band row per offer, a display-only side pane, the status line and wakes inside the Claude Code TUI | `tool:gcc-mods`, `topic:mods`, `phrase:"/hub"` |
| `features/hook-design.md` | Weight a hook's false positives by the cost of a false fire, then match block, warn or nudge to that cost | `topic:hook-design`, `topic:false-positives`, `phrase:"build a hook"` |
| `features/daily-run.md` | The daily run (`gcc-daily`): one manager that runs the gcc's daily jobs in order, checks each result, holds model work near the usage limit, and sends one inbox message a day | `tool:gcc-daily`, `topic:daily-run`, `topic:scheduled-jobs` |
| `features/facts.md` | `facts`: one shared reader for values true right now (usage limits first); other tools open a small file instead of asking the source, and adopt it by adding a source | `tool:facts`, `topic:usage-limits`, `topic:shared-data` |
| `features/model-tier-harness.md` | Mechanics of the model-tier harness: guard-model-tier.sh, its logs, the scheduled reviews and the lm gemini lane | `tool:guard-model-tier`, `tool:lm-gemini`, `topic:model-tier` |
| `features/usage-policy.md` | One reader for every usage window (`policy.sh`), the owner-approved expiring hook snooze, and the lifecycle header on tunable hooks | `tool:policy.sh`, `tool:hook-snooze.sh`, `topic:usage-window` |
| `features/weekly-tags.md` | Notes queued for the owner's Tuesday gcc session in `handoffs/tags/`, written and closed with `handoff.sh` | `tool:handoff.sh`, `topic:weekly-session`, `topic:weekly-review` |
| `features/work-focus-identity.md` | How to address "the agent working on X" when the asking session is gone: project path, then live ipc alias, then message id | `topic:reply-to`, `topic:ipc-addressing`, `topic:work-focus` |
| `style/slop-words.txt` | The owner-edited list of AI slop words (one per line, # comments) that every prose gate reads; edit it to add or drop a word | `topic:slop-words`, `topic:ai-smell`, `phrase:"slop words"` |
| `features/prose-and-voice.md` | Map of every prose, voice and anti-slop capability (rules, personas, skills, hooks, lints, style data) by surface, with overlaps, contradictions and consolidation options; read before adding a writing rule or prose gate | `topic:prose-quality`, `topic:voice`, `topic:ai-smell`, `phrase:"prose gate"` |

### `conventions/`: output/authoring standards

| File | Brief | Primary triggers |
|------|-------|------------------|
| `conventions/doc-naming.md` | YYYYMMDD- prefix, session tags, living-doc rules | `topic:doc-naming`, `phrase:"session tag"` |
| `conventions/asset-management.md` | assets/<type>/ + asset.sh + CWD double-nest | `tool:asset.sh`, `topic:assets` |
| `conventions/pr-screenshots.md` | Screenshots in a PR description: when, how many (1 to 6), cropped to the change, one image or a labelled table, hosting, replacing stale ones | `topic:pr-screenshots`, `skill:pr-description`, `tool:clanky-host` |
| `conventions/release-notes.md` | A release on GitHub or npm: title, order of sections, pictures and where they are hosted, npm's own steps, commands, the check after. `gcc-topic release` | `topic:release`, `topic:npm-publish`, `tool:gh`, `phrase:"cut a release"` |
| `conventions/dates-and-times.md` | Showing and taking dates and times: the owner's eight rulings, and where the kit design and code live in versable-builder to borrow | `topic:dates-and-times`, `topic:timezones` |
| `conventions/project-standards.md` | Standards by project type and the command to audit a repository against them | `topic:project-standard`, `topic:audit` |
| `conventions/cli-help-design.md` | --help structure, colors, columns, no-pager | `topic:cli-help`, `phrase:"--help"` |
| `conventions/cli-tui-standard.md` | The CLI/TUI tool standard with a 74-row audit checklist (which rows a machine checks, which a person judges) | `topic:cli-standard`, `phrase:"audit a cli"` |
| `conventions/pages.md` | Which surface to show something on, plus the shared page kit and page check | `topic:html-output`, `topic:reports`, `topic:artifacts`, `skill:page` |
| `conventions/html-output.md` | Older HTML guidance: the colour system the kit uses, complexity tiers, snippets | `topic:html-output` |
| `conventions/ascii-diagrams.md` | Proactive box-drawing diagrams; /diagram for complex | `skill:diagram`, `topic:diagrams` |
| `conventions/doc-writing.md` | The standard for every human-facing doc: common rules plus tiers for reference docs, READMEs, changelogs, reports and RCAs (§16 genre contract), PR and commit text. Technical doc guidelines + anti-patterns | `skill:write-docs`, `topic:docs-work`, `topic:reports`, `topic:rca`, `topic:changelog` |
| `conventions/language-quality.md` | Ratified prose defect taxonomy (structure, verdict-first, contrast scaffolds, bare ids, option menus, overclaims) and which gate covers which surface | `topic:prose-quality`, `topic:ai-smell` |
| `conventions/rca-template.md` | Incident report section order in plain, neutral statements | `topic:rca` |
| `conventions/readme-template.md` | The standard README structure for this account's projects (banner, what is this, architecture, quick start, by-what-you-came-to-do table, repo structure) | `skill:readme`, `topic:readme` |
| `conventions/absence-run-checklist.md` | Checklist for any run the owner leaves unattended: every lane names its store, row filter and authority; each agent writes its state to disk before it stops | `topic:absence-run`, `topic:overnight`, `phrase:"keep going while I'm away"` |
| `conventions/scratch-files.md` | `_*.claude.md` hygiene + monthly archive to assets/checkpoints | `topic:scratch-files`, `topic:checkpoints` |
| `conventions/gcc-hygiene.md` | Clean ~/.claude: keep/derive/archive heuristics + structural-change (migration) definition | `topic:gcc-hygiene`, `tool:migrate` |
| `conventions/preference-graduation.md` | Graduate recurring preference/vocab signals from insight streams into GLOSSARY / memory / rules | `topic:preferences`, `skill:preference-graduation` |
| `conventions/agent-first-tools.md` | Design doctrine for tools Claude drives: digest deltas, ref contracts, fix-proposing errors | `topic:agent-first-tools`, `topic:cli-for-agents` |
| `conventions/shipped-checks-serve-the-author.md` | A check shipped to someone else's repo: precise may block, imprecise must stay advisory; the stale-claim class only a reader catches | `topic:shipped-tooling`, `topic:qa-checks`, `phrase:"should this block"` |
| `conventions/tui-design.md` | Functional TUI patterns + fzf-as-runtime launcher blueprint + approach selection | `topic:tui`, `topic:fzf` |
| `conventions/mods-handbook.md` | What gcc draws inside Claude Code (statusline and gcc-mods): which surface for what, band-row presets S1/S2/S3, chip, color and link rules, where borrowed community-mod ideas go | `topic:mods`, `topic:statusline`, `tool:gcc-mods`, `phrase:"band row"` |
| `conventions/tui-handbook.md` | How to build a TUI here: the `--__` fzf-app blueprint, features catalog, the trap→fix failure-mode table, testing-without-a-tty, destructive-tool rules, library reference | `topic:gum`, `phrase:"build a tui"`, `phrase:"terminal ui"`, `phrase:"fzf picker"` |
| `conventions/tui-screen.md` | The list-and-preview terminal screen `new-screen.sh` makes: what the template does, live lists, graphs in text, looking at it in colour | `tool:tui/new-screen.sh`, `phrase:"list and preview"` |
| `conventions/tui-traps.md` | Terminal UI traps by symptom: blank lists, dead keys, stale headers, unreadable colours, each with its cause and fix | `phrase:"blank screen"`, `tool:tui/lint.py` |
| `conventions/ui-brief.md` | Read before writing any UI, small tools included: the rules owner-rejected pages missed, each with a check. A hook injects it on the first UI edit | `topic:ui-design`, `topic:dashboard-tool`, `skill:build-ui` |
| `conventions/shared-keys.md` | The one list of keys and behaviours all the owner's apps share (find, open, close, settings, search): read before adding a key, a search box or anything that opens and closes | `topic:keyboard`, `topic:ui-design`, `phrase:"keyboard shortcut"` |
| `conventions/smoothness-testing.md` | Testing a UI for stutter or loading faults: record every frame on an unseen screen, have a model watch the video, and prove both first with a planted-fault clip | `topic:smoothness`, `topic:stutter`, `topic:screen-recording` |
| `conventions/ui-exemplars.md` | UI the owner praised, to copy from: what works, the parts to reuse, how to tune it, and whether it may be shown. First entry: the auth sign-in page with its animated parts diagram and preset template | `topic:login-page`, `topic:animated-background`, `phrase:"good ui example"` |
| `conventions/ui-variant-ideation.md` | Ideate a whole surface whose look is open: one shared brief, one metaphor per variant, parallel seats reading their own frames, a pick on one decision page, then the road from mock to production | `topic:greenfield-ui`, `skill:mock-app`, `phrase:"variants"` |
| `conventions/visual-design.md` | Visual-design reference: OKLCH color harmony, layout/hierarchy, de-chaos rule | `topic:color`, `topic:visual-design` |
| `conventions/dashboard-tools.md` | Build template for single-user dashboard tools: watcher + JSON-state, mutex, atomic writes | `topic:dashboard-tool` |
| `conventions/ui-charter.md` | Give a repeatedly-reviewed UI its own dated charter of owner rulings, plus a count-capped QA round per change | `topic:ui-charter`, `phrase:"every UI round"` |
| `conventions/run-and-observe-affordance.md` | Every project exposes a one-command run-and-observe affordance so verifying is cheap | `topic:run-and-observe`, `topic:verify-affordance` |
| `conventions/large-external-list-scan.md` | Procedure for scanning a vast external list (GH / Linear / Slack): pagination + budget | `topic:large-list-scan`, `topic:pagination` |
| `conventions/hook-authoring-and-review.md` | Checklist for authoring + reviewing gcc hooks | `topic:hook-authoring`, `topic:hooks` |
| `conventions/soft-rails.md` | How to build a soft rail: a gate an agent can step past only through a reasoned, logged skip per call | `topic:hook-authoring`, `phrase:"soft rail"`, `phrase:"step past"` |
| `conventions/callout-boxes.md` | One anatomy for every inline callout: the emoji names the emitter and the rail weight carries severity; render with `box <kind>` | `topic:callout-boxes`, `topic:hook-output`, `tool:box` |
| `conventions/env-access.md` | How gcc scripts read environment variables, and why they have no central config module | `topic:env-access`, `phrase:"env var"` |
| `conventions/github-markdown.md` | GitHub rendering and Actions behaviours that cost real rounds: callouts in details, branch links, stacked squash merges | `topic:github-markdown`, `topic:github-actions`, `topic:pr-description` |
| `conventions/mobile-ux-pattern-palette.md` | A pick-from palette of mobile todo and notes UX patterns mined from seven apps; consult when designing a notes, tasks or mobile-first UI | `topic:mobile-ux`, `topic:ui-patterns`, `phrase:"ux pattern palette"` |
| `conventions/report-writing.md` | Redirect stub: the report genre contract is now section 16 of `conventions/doc-writing.md` | none (stub) |

---

## Skill System

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/skills/GUIDELINES.md` | Mandatory rules for all skills (safety, tools, verbosity, locks, formatting) | Running or writing any skill |
| `~/.claude/skills/runtime-notes.md` | Per-project session history and learnings | Starting a skill run, checking past insights |
| `~/.claude/skills/README.md` | Skill authoring conventions and directory layout | Creating or modifying a skill |

## Custom Skills (`~/.claude/skills/`)

| Skill | Invocation | Brief | Use when... |
|-------|-----------|-------|-------------|
| `skills/designer-reviewer/SKILL.md` | `/designer-reviewer [screenshot-path]` | Reviews UI screenshots against terminal-dashboard aesthetic fingerprints (FP-1–FP-6). Scores 5 dimensions, generates findings + CSS fixes. Calibrated for sys-pier (formerly pm2-manage), visualize-claude, and developer tool UIs | Reviewing any dark-mode dashboard or tool UI for visual consistency against the established design system |
| `skills/doctor/SKILL.md` | `/doctor` | On-demand environment health check: worktrees, pm2 status, disk, WAL staleness, git dirty count, event log health, hook integrity, MCP config validity. Wraps `scripts/health-check.sh` | Running a quick env audit mid-session, or after seeing unexpected hook behavior |
| `skills-parked/autocorrect/SKILL.md` | (parked, mig 0048; not invocable) | Manage typo correction dictionaries: list, add, teach, ignore, log, undo, test, stats. Data in `assets/autocorrect/`, log at `logs/autocorrect.jsonl`; the `hinters/00-autocorrect.sh` hinter still runs | Editing autocorrect dictionaries by hand in `assets/autocorrect/`; the `/autocorrect` command is parked |
| `skills-parked/past-sessions/SKILL.md` | (parked, mig 0048; not invocable) | Browse, search, summarize past Claude Code transcripts in `~/.claude/projects/`. Parked 2026-08-21; the live equivalents are `/revive` (full rehydration) and `/catchup` (checkpoint briefing) | Recalling past conversation content; use `/revive` or `/catchup` today |
| `skills/tag/SKILL.md` | `/tag [target \| "concept"]` | Files something worth keeping into `~/.claude/` at its correct home per PLACEMENT (category x tier), updates every index/pointer, sets the `paths:` lever on scoped rules, promotes to a CLAUDE.md brief only when justified | Enshrining a rule/convention/term/snippet mid-session so it does not die inline |
| `skills/preference-graduation/SKILL.md` | `/preference-graduation [--days N]` | Harvests recurring preference/vocabulary signals from atone/affirm/i-dream/runtime-notes, dedupes vs GLOSSARY+memory, routes each to its durable home (glossary term, global memory, or rule) after per-signal confirm. Wraps `scripts/preference-harvest.sh` | Sweeping the insight streams to bake how-the-user-works into durable config; on "remember how I work" / "bake this in" |
| `skills/gcc-map/SKILL.md` | `/gcc-map [--deep]` | Maps how instruction content loads + the CLAUDE.md doc graph; measures ground truth first, diffs vs what the indices claim, runs a health battery (orphans / broken-links / staleness / always-loaded budget / tier-paths drift) + an unconstrained blindspot pass; writes a durable map to `assets/reports/`. Read-only on config | Auditing gcc structure health, finding drift/orphans/bloat, before a config cleanup |
| `skills/gcc-explore/SKILL.md` | `/gcc-explore [shape\|vital\|cycle <arg>]` | The map's exploratory sibling: renders the config as three panels (SHAPE what it is, MOVEMENT which way it drifts, CYCLE the loops keeping it alive) by CONSUMING MAP.md + `gcc-vitals.sh --json` + the schedulers and ledgers, declares its own staleness, then offers up to 3 observations and dig-deeper verbs. Notices, never adjudicates; findings stay `/gcc-map`'s job. Numbers come from `scripts/gcc-explore.sh`, read-only | Feeling the shape/movement/cycle of the config rather than hunting a defect; onboarding to what `~/.claude` even is; "show me the gcc", "how is it moving" |

## Shared References (`~/.claude/skills/shared/`)

| File | Brief | Read when... |
|------|-------|-------------|
| `skills/shared/doc-naming.md` | Datestamp + session ID naming/tagging rules for all files | Creating any new file or document |
| `skills/shared/safe-delete.md` | `trash` not `rm`; recovery procedures; hook details | Deleting files, or when `rm` is blocked by hook |
| `skills/shared/asset-management.md` | Asset registry: register, find, expire, cleanup via `asset.sh` | Creating screenshots, reports, PDFs, or any non-source file |
| `skills/shared/wal-format.md` | WAL session header, action log, and checkpoint format | Writing WAL entries or parsing WAL for `/catchup` |
| `skills/shared/gum-guide.md` | Interactive TUI patterns with `gum` (choose, filter, spin) | Building skill UIs with terminal prompts |
| `assets/docs/gum-rendering-examples.md` | Visual output gallery: tables, boxes, architecture diagrams, flowcharts, dashboards, color reference: all TTY-safe | Writing `gum_table`/`gum style`/`gum join` output; styling terminal results; composing diagram layouts |
| `assets/docs/port-system-architecture.md` | Port-discipline internals: event-log fold semantics, allocation mutex, owner-boundary rules, fail-open rationale, known edges, sandbox test recipe | UPGRADING ports.sh or guard-dev-server-port.sh (everyday use needs only features/dev-servers.md) |
| `skills/shared/desktop-automation.md` | macOS GUI automation v1: screencapture, osascript, cliclick patterns, usage examples, Phase 2 upgrade spec | Any desktop automation task: screenshots, clicks, window management, Space switching |
| `skills/shared/bash-gotchas.md` | Bash pitfalls: `cat\|jq` pipe hangs, `\|\|`/`&&`/`\|` precedence, when to use Read vs Bash | Before writing any multi-step shell pipeline or file inspection command |
| `skills/shared/lock-file.sh` | File lock acquire/release/check for parallel agent safety | Before any write to shared files (runtime-notes, SKILL.md) |
| `skills/shared/check-path.sh` | Validates path is not in forbidden list | Before any write operation |
| `skills/shared/log-run.sh` | Timestamped entry to `shared/run.log` | At skill start and end |
| `skills/shared/prepend-runtime-note.sh` | Atomic prepend to runtime-notes with lock handling | At end of every skill run |

## Dev Server & Port Scripts (`~/.claude/scripts/`)

| File | Brief | Read when... |
|------|-------|-------------|
| `scripts/desktop.sh` | macOS desktop automation helper: screenshot, windows, click, type, key, space, focus subcommands | Running desktop automation tasks without constructing raw screencapture/osascript/cliclick commands |
| `scripts/goals/session_status.py` | Where a session stands, read from its conversation by Haiku: needs the owner, now, left, done; `--json`, `--session ID`, cached until the session moves on. `/tasks` and the side pane show it | The owner asks what is left, or another tool needs a session's state in plain words |
| `scripts/tui/file-preview.sh` | Reusable rich `fzf --preview` module: jq/bat/xlsx-sheets, degrades to head, always exits 0 | Building any fzf-based picker that needs a file preview pane (plug-and-play; std::claude::tui) |
| `scripts/tui/{colors,tty,require,pick}.sh` | std::claude::tui input library: TTY-gated palette · honest tty probe + bounded read · dep preflight · fzf→gum→read pick ladder (`tui_pick_one`/`pick_many`/`choose`/`confirm`) | Building a shell TUI: source these instead of re-rolling color/tty/pick/confirm |
| `scripts/tui/list.sh` | Live catalog of the tui/ primitives, scanned from the module doc-headers (auto-current) | Run `bash ~/.claude/scripts/tui/list.sh` to see what tui primitives exist before building a TUI |
| `scripts/dev-servers/ports.sh` | The port ledger for the three-tier policy: `scan`, `claim`, `pin`, `reap`, `revive`, `next`. Policy and tiers: `features/dev-servers.md` | Allocating or checking a dev-server port; start here, not with the 30xx/50xx scripts below |
| `scripts/dev-servers/pm2-register.sh` | Older pair-app registrar: registers/deregisters pm2 apps and assigns 30xx/50xx suffixes from the retired scratchpad `port-registry.md`, so its port choice ignores the three-tier policy. Commands: `register`, `deregister`, `change`, `list` | Only to read how old pair apps were registered; allocate new ports with `ports.sh` |
| `scripts/dev-servers/gen-nginx-conf.sh` | Generates nginx `.test` server blocks from the retired scratchpad `port-registry.md` (30xx/50xx rows only). Handles Host header rewrite for Vite/Next.js. `--dry-run` to preview | Regenerating `.test` domains for the older registered apps; it does not see tier-2 or tier-3 claims |

## Personal CLIs (`zcmd` registry)

Personal command-line tools live in the `zcmd` registry (`~/Code/Claude/its-my-config/shell/zcmd/`, symlinked into `~/.local/bin/`). **Start with `zcmd how "WHAT YOU WANT"`:** it names the command for a job across every z-tool, plus `lm` and `claude-ipc`. Browse with `zcmd list` / `zcmd kit`; whether to extend a tool or add one: `conventions/cli-tui-standard.md`, "Find, extend or add a tool"; manage with `zcmd add|rm|edit` (it refuses names that shadow a system binary).

| Command | Brief | Use when... |
|---------|-------|-------------|
| `zconvert` | Convert tabular data between csv/tsv/xlsx/json, any direction; refuses structurally-broken output, preserves long IDs; `zconvert --capabilities`/`-h` for support | Changing a data file's format: prefer over a throwaway pandas/csv/openpyxl script |
| `csync notify phone --title T --text X` | Put a real notification on the owner's phone; it stays until dismissed and never touches the clipboard (csync 5.01 or later) | Something the owner should see on their phone, such as `/notify` |
| `zap` | Hunt + kill a specific process surgically (fzf picker, signal/scope menu, tree view, htop-style `^K`/`^X`) | Killing the right process by port/name/args without nuking everything |
| `memhog` | Rank processes by a memory type (macOS), zero deps | "what's eating my RAM" |
| `zterminal inbox add "SUBJECT"` | A reminder shown in every new terminal tab until cleared; `snooze ID tomorrow` hides it until then, `list` reads them | The owner says "remind me": this is where it goes, not `note remind` (owner ruling, 2026-12-21) |
| `ztrash` | Empty the macOS Trash fast, or pick items in an fzf picker; scans and deletes through `ZtrashHelper.app` (parallel, needs Full Disk Access) with a slower Finder fallback; `--dry-run`, `-y`, `ztrash examples` | Freeing disk after anything moved to the Trash (`vgit space --apply`, `trash`). A helper rebuild drops its Full Disk Access: re-grant in System Settings |

Workspace tool outside zcmd: **`vgit`** (`~/Code/Versable/_tools/git-prune/vgit-prune.py`, run as `~/Code/Versable/vgit.sh`; the owner's shell alias is `vgit`). Finds stale worktrees, branches and rebuildable dependency folders across the Versable workspace; `vgit space` ranks what can be freed by safety and size. Rules in `~/Code/Versable/_tools/git-prune/POLICY.md`, commands in `vgit help`. Its `--apply` moves folders to the Trash, so pair it with `ztrash`.

## Hook Scripts (`~/.claude/scripts/`)

| File | Hook type | Brief | Read when... |
|------|-----------|-------|-------------|
| `scripts/safe-delete.sh` | PreToolUse (Bash) | Blocks `rm`, suggests `trash` with yellow warning | Debugging blocked `rm` commands |
| `scripts/block-nested-claude.sh` | PreToolUse (Write\|Edit\|MultiEdit\|NotebookEdit\|Bash) | Blocks a **write** that would land in `~/.claude/.claude/`: a declared nested target, or a relative `.claude/…` write judged against CWD. Reads/greps/tests of that path are allowed; the directory itself is legitimate project-scoped config. Tests: `scripts/block-nested-claude.test.sh` | Debugging a blocked nested-path rejection; writing skills that default to `.claude/output/...` |
| `scripts/emit-event.sh` | Multiple hooks (SessionStart, Stop, UserPromptSubmit, PostToolUse, PreCompact, PostCompact) | Appends one JSONL line per hook firing to `~/.claude/events.jsonl`; flock-guarded, async, fails soft | Debugging event log gaps; querying `events.jsonl` for cross-project activity |
| `scripts/find-events-log.sh` | Utility | Resolves path to the global `events.jsonl` so skills don't hardcode | Writing a skill that reads the event log |
| `assets/asset.sh` | CLI tool | Register, find, expire, cleanup managed assets | Creating or finding non-source files |
| `assets/MANIFEST.md` | Registry | Tracks all managed assets with metadata | Browsing or auditing registered assets |
| `scripts/auto-format.sh` | PostToolUse (Edit\|Write) | Runs Prettier on modified files | Debugging auto-format behavior |
| `scripts/session-mgmt/pre-compact-checkpoint.sh` | PreCompact (auto) | Saves checkpoint before auto-compaction | Debugging lost context after compaction |
| `scripts/notification-context.sh` | Notification | Sends macOS notifications on idle/elicitation | Debugging notification delivery |
| `scripts/permission-notify.sh` | PermissionRequest | Notifies user of pending permission requests | Debugging permission flow |
| `scripts/statusline/statusline.sh` | statusLine | Renders the status bar content | Modifying status line display |
| `statusline.conf` | Config | Segment profiles (default/minimal/full/debug) | Toggling statusline segments on/off/auto |
| `scripts/process-stats-daemon.sh` | Background, one a session | Everything slow the status line shows, each figure at its own pace | Debugging process stats display |
| `assets/static/easing-lab/` | Tool | Easing lab: tune an idle rise along a curved path (and optional hover) on a real image, shape cubic-bezier or multi-point linear() curves, copy the CSS. Open `index.html`; README covers controls, CSS model, rebuild | Tuning a CSS animation's easing or path, an idle float, a hover that jumps, or a motion that reads as a loop |
| `conventions/animation-guide.md` | Convention | Animation guide for any medium. You derive your own homework and checks. It also covers forms, sourced numbers, content variants and off-states | Any animation job: a sketch, a loader, a banner, a GIF |
| `assets/static/statusline-features.md` | Reference | 30 statusline features with implementation status | Adding statusline widgets or evaluating external tools |
| `scripts/hooks/bash-front.py` + `bash-guards.json` | PreToolUse (Bash) | The one hook a shell command waits for: starts only the guards the command could concern. The password, secret-file and system-folder guards stay registered on their own. A new shell guard goes in the table, not in settings.json; then run `bash-front.test.py` and `bash-front-replay.py` | Adding or debugging a shell guard |
| `conventions/testing-guide.md` + `scripts/suites/suites.py` | Convention, tool | What to test by project size, and which checks run when: core, two sets a week in turn, full, planted breaks; one table a project, `tests/suites.json` | Building a suite, adding a check, a long test run |
| `scripts/tab-title/title.py` | SessionStart, UserPromptSubmit, PreToolUse, PermissionRequest, Stop, StopFailure | Writes the tab's symbol and short name | Debugging tab title behavior |
| `scripts/session-mgmt/session-summary.sh` | Stop | Generates session summary on exit | Debugging session-end behavior |
| `scripts/cost-alert.sh` | Stop | Cost velocity alerts with ring buffer | Debugging cost tracking |
| `scripts/diff-preview.sh` | PostToolUse (Edit\|Write) | Shows inline diff preview after edits | Debugging diff display |
| `scripts/tool-counter.sh` | PostToolUse | Counts tool calls per session | Debugging tool usage stats |
| `scripts/session-mgmt/turn-counter.sh` | UserPromptSubmit | Counts user turns per session | Debugging turn tracking |
| `scripts/session-mgmt/turn-start.sh` | UserPromptSubmit | Writes atomic `~/.claude/.turn-state/<sid>.json` + WAL `turn_start` entry before Claude processes the prompt. Pairs with `turn-end-cleanup.sh` and `detect-stale-session.sh` to detect mid-turn crashes | Debugging stale turn-state files; adjusting turn-counter behavior |
| `scripts/session-mgmt/turn-end-cleanup.sh` | Stop | Clears `<sid>.json` and `heartbeat-<sid>` counter from `.turn-state/` on graceful exit so they aren't flagged as a crash | Debugging `detect-stale-session.sh` false positives (if Stop hook didn't fire) |
| `scripts/session-mgmt/detect-stale-session.sh` | SessionStart (NOT async) | Scans `~/.claude/.turn-state/` for orphan turn files (<48h) and `~/.claude/wal.jsonl` for dangling `session_start` without matching `session_end` (<24h); emits `additionalContext` prompting `/catchup` if either signal fires | Debugging why a session did/didn't see the catchup prompt on startup |
| `scripts/session-mgmt/heartbeat.sh` | PostToolUse (catchall) | Increments `heartbeat-<sid>` counter; every Nth call (default 10, `CLAUDE_HEARTBEAT_INTERVAL` overrides) writes a WAL `heartbeat` action. Gives /catchup a tight bound on last-known-good state in long sessions | Tuning heartbeat frequency; debugging missing heartbeats in WAL |
| `scripts/wal/bash-wal.sh` | PreToolUse + PostToolUse (matcher=Bash) | Writes `bash_intent` (Pre) and `bash_closed` (Post) WAL actions with cmd preview, `uid=<short>`, and `status=ok\|error\|interrupted`. Lets /catchup see which shell command was in flight if a session crashed mid-Bash | Reconstructing crashed session's last shell command; tuning cmd preview length |
| `scripts/claude-resilient.sh` | **DEPRECATED**: do not use | Exit-code-gated retry wrapper that works for neither case: interactive never exits non-zero on a transient 429 (so retry can't fire); headless `-p` retry is bare `claude --continue` which drops the prompt. Verified 2026-06-18 (`assets/reports/20260618-api-error-48h-analysis`). | Nothing: kept as a record. Interactive recovery → `scripts/hooks/api-recovery-nudge.sh`; fleet recovery → `scripts/fleet-triage.py`. Do NOT alias `claude` to it. |
| `scripts/session-mgmt/post-compact-recovery.sh` | PostCompact | Restores critical context after compaction | Debugging post-compact state |
| `scripts/shell-mem/` (was `diy-mem/`) + dispatcher `scripts/shell-mem.sh` | Multiple hooks | Shell memory system (init, track, inject, mark-done): invoke via `shell-mem.sh <subcommand>` | Debugging shell history tracking |
| `scripts/rotation/rotate-events.sh` | Stop (async) | Archives `events.jsonl` when it exceeds 50MB (gzip → `assets/backups/events-archive/`); fails soft | Debugging event log rotation; adjusting threshold via `EVENTS_ROTATE_THRESHOLD` |
| `scripts/rotation/rotate-wal.sh` | Stop (async) | Archives `wal.jsonl` (both global `~/.claude/wal.jsonl` AND project-local `$CWD/.claude/wal.jsonl`) when it exceeds 5MB. Label in archive name distinguishes `global` vs project | Adjusting threshold via `WAL_ROTATE_THRESHOLD`; debugging missing WAL after rotation |
| `scripts/rotation/prune-backups.sh` | CLI / weekly | Trashes items in `~/.claude/assets/backups/` older than 180 days (override via `BACKUP_RETENTION_DAYS`). `--preview` / `--apply`; uses `trash` for recoverable deletion | Reclaiming disk; checking what's about to expire |
| `scripts/schedule/schedule.sh` | CLI tool (`std::claude::schedule`) | gcc-schedule v0.5: `add` (one-shot via `--at`, recurring via `--daily-at` / `--weekly <dow>`) / `list [--all]` / `inventory` / `doctor [--check-calendar]` / `show` / `run` / `logs` / `enable` (alias `resume`) / `disable` (alias `pause`) / `duplicate` / `register` / `rm`. Always prints a `PLANNED:` block before mutating; `--dry-run` exits after that block. `--cron` is intentionally rejected: focused flags only. Supports `--env KEY=VAL` (repeatable), `--working-dir <path>`. Per-name dir at `~/.claude/scheduled/<name>/`. Registry at `~/.claude/scheduled/registry.json`. Aliased to `gcc-schedule` in `~/.zshrc` | Scheduling any launchd job (Ghostty wake, daily digest, weekly review, deferred command); adopting an existing manually-built plist; auditing what's loaded via `inventory`; checking drift via `doctor` |
| `scripts/schedule/INSTRUCTIONS.md` | Doc (`std::claude::schedule`) | Claude-facing usage contract for gcc-schedule. Covers the three scheduling modes (one-shot, daily, weekly), the PLANNED-block self-check discipline, why `--cron` is absent, common patterns, what NOT to do, and when to halt + ask the human. Linked from `help` and from this row. | Before invoking `gcc-schedule add` for the first time in a session; deciding which scheduling mode fits an ambiguous request |
| `scripts/validate-memory.sh` | CLI / CI | Scans `~/.claude/projects/*/memory/*.md` for file-path references and flags ones that no longer exist. Placeholder patterns (`/path/to/`, `<foo>`, `YYYY`) are filtered out. Exit code 1 on stale refs | Auditing memory system for rot; wiring into CI or a /doctor deep-check |
| `scripts/test-hooks.sh` | CLI / CI | 16 tests covering block-nested-claude, safe-delete, emit-event (duration/error flags), rotate-events, rotate-wal, validate-memory. Uses `HOME`-override for isolation. `--filter <substr>` narrows scope. Exit 1 on any failure | Verifying hook behavior before registering new entries; regression-testing after edits to hook scripts |
| `scripts/wal/wal.sh` | CLI helper | Appends JSONL lines to `.claude/wal.jsonl` (or `~/.claude/wal.jsonl`). Wraps `jq -cn` for safe escaping. Kinds: session_start/action/decision/agent_start/agent_done/checkpoint/session_end | Writing WAL entries safely: never hand-compose JSONL |
| `scripts/pr-title/pr-title.py` | CLI, and the title step of `scripts/hooks/guard-pr-title-tags.sh` | Writes a PR title from a branch's commits and diff (`-C <checkout> --json`). Run it before every `gh pr create` and start from its title. If you did not, the hook refuses the first create for that branch head and shows the title, then takes whatever title you pass. Records per head live in `~/.claude/state/pr-title/`; a branch checked out nowhere gets a "title step skipped" note | Before opening any PR, or when the hook shows a standard title |
| `scripts/wal/wal-convert.sh` | CLI one-shot | Converts legacy `wal.md` → `wal.jsonl` via python3 state machine. Tolerant of real-world format variance (id-date headers, `**Goal:**`, bullet actions). `--dry-run`, `--output <path>` | Migrating an old markdown WAL to the JSONL format |
| `scripts/hint-injector.sh` | UserPromptSubmit | Runs all hinters from `~/.claude/hinters/` in sort order, aggregates hints into single additionalContext injection | Debugging hint pipeline, adding new hinters |
| `hinters/00-autocorrect.sh` | Hinter (via hint-injector) | Layer 0/1 typo correction: custom-terms whitelist + known-typo map. Logs to `logs/autocorrect.jsonl`. ~34ms | Debugging autocorrect behavior, false positives |
| `assets/autocorrect/` | Data files | `custom-terms.txt` (118 terms), `typo-map.txt` (213 mappings), `blacklist.txt` (3 entries) | Managing autocorrect dictionaries by hand (the `/autocorrect` skill is parked) |

## Blueprint & Design Surfaces (`~/.claude/code/`)

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/code/README.md` | `std::claude::code` cluster: reference material for things to build (roadmaps, design sketches, templates) vs. `::scripts` (runtime) vs. `::improvement` (backlog) | Navigating design docs; deciding where a new proposal / roadmap / template belongs |
| `~/.claude/code/ideas/` | `std::claude::code::ideas`: design sketches and roadmaps you intend to build (vs. `::improvement::ideas` which is ungraduated backlog) | Starting a concrete design doc for a new feature |
| `~/.claude/code/templates/` | `std::claude::code::templates`: reusable file skeletons (SKILL.md, script, migration doc templates) | Scaffolding a new skill / script / migration from a template |
| `~/.claude/code/templates/spinner-demo.ts` | Drop-in pulsing terminal spinner: braille + pulse-dot styles, time-based animation, exports `startSpinner({style, label})`. Run `bun spinner-demo.ts` to preview. [notion-sync@2026-04-30] | Adding a CLI loading indicator that pulses like Claude Code or npm |
| `~/.claude/code/terminal-tooling-notion-sync.md` | Reusable CLI tooling patterns from notion-sync: gum wizards, env validation, progress bar+ETA, osascript notifications, defaults file, adaptive rate limit, retry passes, content-addressed cache, crash-safe partial save, run-logs JSONL. Each section has code snippets + commit references. [notion-sync@2026-05-01] | Building any Bash+bun/node CLI that needs polished interactive UX |

## Scratchpad & Working Memory

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/scratchpad/README.md` | Scratchpad system docs (local + global tiers, scripts) | Using scratchpad for plans or learnings |
| `~/.claude/scratchpad/global/` | Cross-project patterns and reusable references | Looking for patterns from other projects |
| `~/.claude/dev-servers/port-registry.md` | Derived view of port claims and pins, regenerated by `ports.sh scan` (never hand-edit) | Starting a dev server or checking which port is taken |

## Persistent Memory

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/projects/.../memory/MEMORY.md` | Per-project memory index (auto-memory system) | Recalling user preferences, past decisions |
| `~/.claude/.mcp.json` | **Active global MCP servers**: dot-prefixed, this is what Claude Code reads | Adding/removing global MCP servers. ⚠ Never create `mcp.json` (no dot): it is silently ignored |
| `~/.claude/mcp-catalog.json` | Pre-configured MCP server definitions for `/add-mcp` | Adding MCP servers to a project: NOT the active server list |
| `skills/shared/mcp-config.md` | Full MCP file reference, gotcha notes, server inventory | Any MCP config work: read this before touching MCP files |
| `~/.claude/disabled-plugins.json` | Registry of disabled plugins with reasons | Re-enabling plugins for specific projects |

## Agents & Personas

| File | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/agents/quick-query-resolver.md` | Custom agent for fast, focused answers | Handling quick technical questions |
| `~/.claude/personas/` | Role presets (data-engineer, fullstack, researcher) | Switching Claude's expertise profile |

## Upgrade Reports & Backups

| Path | Brief | Read when... |
|------|-------|-------------|
| `~/.claude/assets/reports/20260621-large-review-strategy/REPORT.md` | **Large Review Strategy**: reusable calibrated playbook for reviewing a big / distributed change (large PR, restructure, bulk sweep, many files): review by transformation-TYPE not file order, trust green CI, stakes-order, cheap agent pre-flag greps. Backed by a 6-discipline MAGI panel (code / peer-review / wiki / editorial / large-diff + jester) in `magi-panel/`. Auto-surfaced by hinter `20-large-review-strategy.sh`. | Designing how to review any large or distributed contribution; "how much effort does this review deserve"; "the diff is enormous, where do I look" |
| `~/.claude/assets/reports/20260417-0144-phase12-complete/index.html` | Phase 1+2 upgrade final report (minimal style). Covers async-flip audit, global event log, /doctor + /past-sessions skills, WAL JSONL migration, backup + revert paths | Reviewing what Phase 1+2 changed; deciding what to revert; grepping for "why did we touch X" |
| `~/.claude/assets/reports/20260417-phase12-complete.md` | Source markdown for the above report (reusable with `/create-report --style <other>` via `data.json`) | Restyling the upgrade report, citing sections in other docs |
| `~/.claude/assets/backups/20260417-phase12-upgrade/` | Pristine settings.json backup + 130-line RESTORE.md with symptom→cause table for Phase 1+2 reverts | Reverting a specific Phase 1+2 change, or diagnosing hook misbehavior introduced after 2026-04-17 |
| `~/.claude/events.jsonl` | Global, append-only event timeline (JSONL). One line per hook firing: `ts`, `event`, `session_id`, `cwd`, `project`, `prompt_preview`, plus `duration_ms`/`error` on PostToolUse and `cost_delta_usd` on Stop when available | Querying cross-project activity: "when did I last run /commit", busiest projects, events-per-hour, slow-tool outliers |
| `~/.claude/proposals.jsonl` | **Cross-session improvement backlog.** Append-only JSONL filed by any session that notices a reusable improvement. Surfaced via `propose.sh list` when the user asks "what else can be improved?" | Filing an improvement mid-task, or responding to meta-questions about `~/.claude/` upgrades |
| `~/.claude/scripts/propose.sh` | CLI for the backlog: `add` / `list` / `show` / `done` / `reject`. flock-guarded, jq-safe escaping | Filing or triaging proposals |

## Widgets (`~/.claude/widgets/`)

| File | Brief | Read when... |
|------|-------|-------------|
| `~/Code/Claude/switchboard-mac/docs/user/guide.md` | What Switchboard already does, tab by tab: Agents policy, Approvals, Queue, Ledger, Runtime (starts and stops pm2 services), Machine, Controls. Headless checks an agent can run without the screen: `Switchboard --dump` (Machine and Remote rows), `--dump-policy` (Agents rows), `--snapshot out.png --tab NAME` (draws a tab to an image) | Before answering "can Switchboard do X", before proposing a Switchboard feature, and before telling the owner what a tab shows |
| `~/Code/Claude/switchboard-mac/hub/` | The session hub and scanner (moved here 2026-10-03 from ~/.claude/widgets/claude-instances): phone-facing transcript pages on :5400 under pm2 as `session-hub`, and the scanner Switchboard's Sessions page reads. The old menu-bar dropdown is retired | Debugging the hub, the scanner, or session data flow |
| `~/Code/Claude/switchboard-mac/hub/native/build.sh` | Builds the retired menu-bar app (kept only because the hub suite compiles it) | Not for daily use |
| `~/Code/Claude/switchboard-mac/hub/native/color-sampler.swift` | One-off color sampler: SwiftUI window with `NSVisualEffectView(.menu)` vibrancy material, toggleable color swatches per group, auto-saves picks to `/tmp/color-sampler-result.json`. Compile: `swiftc -O -framework SwiftUI color-sampler.swift -o /tmp/color-sampler`, launch: `open /tmp/color-sampler` | Selecting colors that look good on macOS translucent/vibrancy backgrounds (NSMenu, NSPopover). Reusable for any future color contrast work on macOS |
| `~/Code/Claude/switchboard-mac/hub/lib/scan.sh` | JSON scanner: live sessions with their attention state (needs you / working / idle), history. Fields Switchboard reads: `~/Code/Claude/switchboard-mac/hub/docs/contract.md` | Understanding widget data sources |

## External References

| File | Brief | Read when... |
|------|-------|-------------|
| `~/Code/Claude/visualize-claude/templates/_agent-infra/` | pm2 + dev server templates (PORT-POLICY, PM2-FRAMEWORK, LOCAL-DOMAINS, ecosystem templates) | Setting up new agent app infrastructure |
| `~/Code/Claude/sys-pier/` | The local tool for what is running on this Mac (the old pm2-manage dashboard, renamed): the service hub in `hub/` at :3999 (pm2 service `service-hub`) lists, starts, opens and stops pm2 services, and its System page shows ports, sessions, launch agents, nginx routes and cron jobs. The earlier dashboard at :5042 is out of use. Guide: `features/dev-servers.md` | Managing pm2 processes, seeing what is running, extending the hub |

---

## Maintaining this index

- **Adding a new file**: Add a row to the appropriate table above. Include a 1-sentence brief and a trigger condition.
- **Removing a file**: Delete the row. Check CLAUDE.md and GUIDELINES.md for stale references.
- **Moving a file**: Update the path here, in CLAUDE.md, and in GUIDELINES.md.
- **Rule**: Every dedicated config file must appear in this index. If it's not here, agents won't find it.

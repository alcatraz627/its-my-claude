---
brief: The gcc-mods plugin draws owner surfaces inside the Claude Code TUI (clickable paths, one band row per offer, a display-only side pane, the status line, wakes). No hook router since 2026-10-15.
triggers:
  - tool:gcc-mods
  - topic:mods
  - topic:plugin
  - phrase:"/hub"
  - phrase:"the hub"
  - phrase:"catchup band"
  - phrase:"hook_owner_wrap"
related:
  - mods/gcc-mods/README.md
  - conventions/mods-handbook.md
  - scripts/hooks/hook-common.sh
  - features/hooks-tui-limits.md
  - assets/reports/20261015-queue/q-design-mods-trim.md
tier: 2
category: features
updated: 2026-10-15
stale_after_days: 60
---

# gcc-mods

Claude Code mods (early access, CLI 2.1.291) can draw in the TUI, which hooks never could. `~/.claude/mods/gcc-mods` is gcc's mod. Since the 2026-10-15 trim it draws home paths as clickable absolute links (notes and text files open in the doc viewer at `localhost:5106/doc`), one band, one status line, a display-only side pane, and the timers that wake an idle session when a decision page is answered or a seat report lands. Every band offer (a pending decision page, the resume offer after a clear, continue when agent-ready rows are open, the core-dump insert past 70 percent, reads owed, pasted images) is one line in the same shape, preset S1 of `conventions/mods-handbook.md`; S2 and S3 stay selectable with `/hub preset`. `/hub side` opens a pane of Tasks, MCP servers, plugins and injections that has no button or input. `/hub on` carries over a `/clear`. The six-tab hub pane, snippets, and the hook router are gone. The README holds the per-surface table.

Mail counts only messages the broker lists as queued or delivered; a surfaced message was already shown to the agent and never wakes the session.

## For a hook author

There is no router any more, so `hook_owner_wrap` output reaches the model as plain text whether the mod is on or off. Write owner-facing text so it reads correctly as text, and keep any duty for the model outside the tagged block. The Codex adapter still unwraps the tag in `gcc_ctx_of`.

## How it loads

Every session loads it through `CLAUDE_CODE_PLUGIN_DIRS` in the `env` block of `~/.claude/settings.json`, and it starts off: nothing is drawn until `/hub on` turns it on for that session, or the `startOn` switch in `/config` turns it on everywhere. To stop loading it at all, remove that env entry; it takes effect in new sessions.

## Other gcc mods

`~/.claude/mods/no-attribution` loads the same way, as a second path in `CLAUDE_CODE_PLUGIN_DIRS`, and is always on. It removes Claude Code's instruction to sign commits and PRs or link the session, which the owner bans. It counts each removal by week (`/no-attribution`, and `~/.claude/logs/mods/no-attribution.json`). `guard-commit-signature.sh` stays as the backstop and now logs its blocks to the warn ledger. Compare the two after a few weeks before loosening the guard (owner, 6 Dec).

`~/.claude/mods/owner-rules` loads the same way. It rewrites Claude Code text that contradicts an owner rule: today the Artifact tool's "publish without being asked" advice, replaced by `rules/no-unasked-artifact-publish.md`. It counts each rewrite in `~/.claude/logs/mods/owner-rules.json`, and `guard-artifact-unasked.sh` now logs its blocks too. It also trims two reminders Claude Code repeats: the task reminder lists open tasks only, with a count of the finished ones, and the output style line comes once a turn instead of after every tool call. A helper gets one line in place of the skill list, so it starts about 13,500 tokens lighter; a skill named in its brief still loads. On 6 January, `tokens.py` from the tool-call audit should show the task reminder at under a third of its 23 December share. Both mods are canaries until the next weekly review (owner, 6 Dec).

`~/.claude/mods/mod-probe` also loads the same way. It changes nothing: it records every reminder type Claude Code injects, the system prompt's section ids and the attribution texts in `~/.claude/logs/mods/mod-probe.json`, so new mods aim at what is really there. Take its path out of `CLAUDE_CODE_PLUGIN_DIRS` once its questions are answered. The candidates it serves: `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261206-2200-mod-candidates/survey.md`.

## Checks after a CLI update

Call the binary by path, `/Users/alcatraz627/.local/bin/claude`, because the bare name refuses `plugin test` from inside a session. Run `claude plugin validate`, `tsc` against the laid types, and `claude plugin test` on `~/.claude/mods/gcc-mods`. The types file's first line names the CLI version that wrote it. The three validator rules the types cannot express: `$` is followed only into functions declared in the module file, an event is registered without a matcher at most once per module, and every `$.state` reference is spelled with literal `plugin` and `key`.

## Hard rules the tests pin

No Button carries a `hotkey`, nothing opens with focus, and nothing writes over a prompt draft (text goes in at the cursor). Each has a test in `hooks/gcc-mods.test.tsx` that was watched failing.

## Not built

Push approval buttons (owner, 2026-10-06: the Switchboard is the unified place for approvals).

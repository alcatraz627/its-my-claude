---
brief: The Ghostty tab shows one symbol for a session's state and one short name. Hooks set it; `tab-title.sh state <name>` sets it by hand.
reader: agent
triggers:
  - tool:tab-title
  - topic:terminal-title
  - topic:ghostty
  - phrase:"tab title"
related:
  - scripts/tab-title/title.py
  - scripts/tab-title/title.test.py
tier: 2
category: features
updated: 2026-12-23
stale_after_days: 180
---

# Tab title

`⠿ gcc-work`: one symbol, one short name (owner, 2026-12-23). Branch, task, mail count and permission mode are not in the tab.

| Symbol | State | Set when |
|---|---|---|
| (none) | `new` | the session starts or is cleared |
| ⠿ | `work` | a message arrives |
| ◌ | `job` | the turn ended with its own background job running |
| ⇄ | `agent` | the turn ended with a question to a live session open, under an hour old |
| 🟠 | `needs` | stuck on the owner: a question or approval on screen, a reply ending in a question or `If no reply: hold, …`, a box with a Needs you row |
| 🟡 | `yours` | not stuck: a reply ending in `If no reply: <action>`, a box with a Waiting on you row |
| ✓ | `done` | none of the others apply |
| ■ | `saved` | the reply is a core-dump box with no Needs you row |
| ⏸ | `paused` | the turn stopped on a usage limit |
| ✕ | `failed` | the turn's last test or build failed, or the turn stopped on another error |

At the end of a turn the order is: needs, job, agent, saved or yours, failed, done.

## By hand

```bash
bash ~/.claude/scripts/tab-title/tab-title.sh state needs   # until the next message
bash ~/.claude/scripts/tab-title/tab-title.sh show          # every open tab
bash ~/.claude/scripts/tab-title/tab-title.sh list          # the symbols
```

Set one only when the hooks cannot know it, such as a login the owner has to do. `status ok|error|blocked|idle` still works; `focus`, `intent`, `mode`, `set`, `glyph` and `raw` do nothing.

## Names

- The name given with `/rename` or `claude --name`, else the folder. A name Claude Code made up is not used.
- One word: up to 12 letters. Several parts: whole up to 10 characters, else the first part (`idream-audit-monthly` shows `idream`).
- Two open tabs that would read the same each keep one more part.

## How it works

`scripts/tab-title/title.py hook <verb>`, from `settings.json` and the hook orchestrator:

| Verb | Event |
|---|---|
| `start` | SessionStart (`hook-orchestrator/SessionStart.tasks`) |
| `prompt` | UserPromptSubmit |
| `needs` | PreToolUse on AskUserQuestion and `mcp__inputs__*`, PermissionRequest |
| `stop` | Stop (`hook-orchestrator/Stop.tasks`) |
| `failure` | StopFailure |

- The title goes to the terminal of the session's own process: pid from `~/.claude/sessions/*.json`, tty from `ps`. Hooks have no `/dev/tty`.
- No event reports an answered question, so `needs` starts a watcher that puts `work` back when the transcript grows.
- A keep-warm wake answered with "warm" leaves the tab as it was.
- State: `/tmp/claude-tab/<session>.json`. What Ghostty shows: `osascript -e 'tell application "Ghostty" to get name of every terminal'`.
- `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` in `settings.json` keeps Claude Code from writing its own title.
- A title set by hand in Ghostty wins until it is reset there.
- The symbol does not spin. Codex can turn its own because it draws the whole screen; here it would be a second writer in the same terminal ten times a second.

Tests: `python3 ~/.claude/scripts/tab-title/title.test.py`

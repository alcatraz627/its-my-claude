# gcc-mods guide

Everything the mod draws reads files the shell tools already write. The one pane it can open, `/hub side`, only displays. Nothing needs a key.

## Where things appear

```
┌───────────────────────────────────────────────────────────────────────┐
│ transcript                                                            │
│   paths drawn absolute and clickable                                  │
│   seat landings and peer mail as one line                             │
│   dim line: a Stop hook sent the reply back                           │
├───────────────────────────────────────────────────────────────────────┤
│ band (above the prompt): images row if any, then one offer or nothing │
├───────────────────────────────────────────────────────────────────────┤
│ status line   ctx 42% used · wk 61% · 2 gates · 1 ready · ✉ 1 · idle  │
└───────────────────────────────────────────────────────────────────────┘
```

## Commands

- The mod starts off in every session and draws nothing. `/hub on` turns it on for this session; `/hub off` silences it again. `startOn` in `/config` makes it start on everywhere.
- `/hub on` carries over a `/clear`: the session that follows starts on, once, in the same terminal. A session you turned off, or one that ended any other way, is not carried.
- `/hub band` hides or shows the band. The `✕` at the end of every band row does the same.
- `/hub side` opens the side pane, `/hub side <tab>` switches it (overview, tasks, decisions, files, desk, inbox, mcp, plugins, mods, injections, context), and `/hub side off` closes it.
- `/hub files <words>` shows the Files tab filtered to the paths holding every word (any case); `/hub files` alone clears the filter. `/hub pin <n|path> [project|global]` pins a row, by its number in the list as shown or by an absolute or `~/` path, for this project (default) or for every project. `/hub unpin <n|path> [project|global]` takes it off, from one scope or both.
- `/hub preset S1|S2|S3` changes the band look (below).

## The band

One offer at a time, first match wins, and an empty band when nothing matches. Every offer is one line in the same shape:

```
[kind chip] title · detail · link        [primary] [secondary] ✕
```

The chip carries the kind (decide, resume, continue, context, owed, images) in its own color. The link is a real link that underlines when the pointer is on it, never a bare URL. One button is the main action; the others are plain. `✕` hides the band and turns red under the pointer.

| Row | When | Link | Buttons |
|---|---|---|---|
| decide | a page filed for this folder or this session waits | the page | none |
| resume | after clear, resume or compaction | the checkpoint, opened natively as a file | `load (/catchup)` · `copy path` · `skip` |
| continue | the agent stopped with agent-ready rows open | none | `continue` · `not now` |
| context | the window is past 70 percent used | none | `insert /core-dump` |
| owed | an acceptance row or a gated row waits on you | none | none; `/tasks now` lists them |
| images | the prompt draft holds `[Image #n]` | none | `open` per image · `view` · `copy path` |

The images row sits above whichever offer applies. `open` runs macOS `open` on that image file. `view` opens an unfocused pane with the images larger and their file paths as text; the pane has no buttons. `copy path` copies the image file path (all of them, one per line, when there are several) and toasts. If the image file cannot be found, the row says so and offers no button. The draft is read once a second.

The look is preset S1 by default. S2 puts an accent bar on the left with the link and buttons on a second line, and S3 draws a rounded box. They stay selectable with `/hub preset S2` and `/hub preset S3` for offers that need more room.

## The side pane

`/hub side` opens a pane that only shows things. It has no button and no input, so it does nothing even if you click into it, and it never takes the keyboard when it opens. It docks beside the transcript in fullscreen at 110 columns or more, and sits above the prompt otherwise. A dim strip at the top names the tabs and marks the current one; switch with `/hub side <tab>`.

The tab strip is not a row of buttons because the mods API has no way to give the keyboard back to the prompt after a press, and a pane that kept the keyboard is how a long prompt gets eaten. The command always works.

- Overview (default): five sections, each at most six lines (heading, up to four items one per line, a pointer to its tab). Over four items, three show and one line folds the rest into a count; things needing attention come first.
- Tasks: where the session stands, in four groups: Needs you (with the step), Now, Left, Done. A small model reads the conversation and the task list through `scripts/goals/session_status.py`, only while this tab is open: when it opens and at the end of each turn. Until the first read lands, or when it fails, the tab lists the session's tasks with id, status, blocked-by and subject.
- MCP: name, state, tool-schema tokens (in the window now / all), transport, command or URL, and the config file that declares the server. From `claude mcp list` (on open, at most every ten minutes) plus the server names in the config files. Env values, headers and key-like arguments are never shown; a hidden word reads `<hidden>`.
- Plugins: name, enabled or off, version, an estimate of context tokens (skill listings plus MCP schemas the plugin ships; its agents, commands and hooks are not itemized), marketplace and install path.
- Files: every file Claude wrote, edited or named in this project, one row each: number, age, how (write, edit, text or pin), a scope chip (`project` or `global`) on pinned rows, and the absolute path, never cut. Pinned rows come first, then the newest. A project is the frontdesk place that holds the session's folder (its name heads the tab), or the folder when frontdesk has none, so rows survive `/clear` and new sessions in the same place. Collected while the mod is on: from Write, Edit and NotebookEdit calls that went through, and from absolute or `~/` paths in replies that are files on disk. Search and pins are commands (`/hub files`, `/hub pin`) because the pane takes no keyboard.
- Desk: the frontdesk cards waiting on you, one line each, led by a state word (`answered`, `asked`, `unsorted`, `gate`) with the card number, project, age and first words, then its recent events (`sent`, `reply`, `created`...). It reads the poll the status line already runs, plus one `GET /api/recent` when the tab is read; it writes nothing to the desk.
- Inbox: this session's ipc mail, one line each: `new`, `seen` or `sent`, from, kind, age and first words, unread first. It only peeks (`claude-ipc inbox`, never `--consume`).
- Injections: for this session, per hook: event, count, characters, `~tok` (characters / 4), when it last fired, and the script file (marked `(guess)` when matched from the name only).
- Context: what is taking up the window. A `real` line (the last response's input tokens against the model's window, from the status data) and an `estimate` line (the engine's own count against the compaction window, with where autocompact starts), then one row per category (system prompt, tools, MCP tools, memory files, skills, messages, free space, buffer) with tokens, share of the compaction window and a block bar, then the five memory files that weigh most. Every engine figure carries a `~` because it is an estimate and need not match the real total. It reads `n/a` when the engine gives no breakdown. Counting is local; the tab never asks for the full count.

Rows are one item each and are cut at the pane width, never shortened with an ellipsis; a wider pane shows more columns. A token column reads `n/a` when the engine gives no context breakdown.

The pane is not read while it is closed. The Context tab refreshes with the other tabs (on open and each minute while the pane is open), with no timer of its own.

## Clicking a task id

`#63` in a reply is a link when this session has that task, with the mod on or off. A plain click opens a small pane with its title, state, what it waits for and its notes; Escape closes it. `/hub task 63` prints the same for an id read elsewhere. `PR #63` and `issue #63` are left alone.

## Clicking a file link

On or off, the mod draws every row that names a file: a reply with file links, the Write, Update, Edit Notebook and Read rows, and the files an agent sends. A plain click on one of those links opens the file itself in Chrome (`file:///...`), where better-file-browser draws it. No local server is involved. A picture (png, jpg, gif, webp, heic, tiff, bmp, svg) is shown selected in Finder instead (`open -R`). Off counts too, because a file link left to the engine opens as raw text in its own viewer. The browser is `BROWSER` in `hooks/register.tsx`. Web links stay the engine's, and a ctrl, alt or cmd click still goes to the engine's own viewer, which the mods API cannot turn off.

## Record boxes

When a turn records an atone, affirm, pin or proposal and the reply does not show it, the mod draws the record's box (from `scripts/box/record-box.py`) as a dim transcript line under the reply, so the agent is not sent back to paste it. This runs with the mod on or off. The creation-box gate still sends the reply back for any record the mod could not draw, and in a session that does not load the mod.

## Keys and the prompt box

No button has a hotkey. Press one with the mouse, or focus the band with `ctrl+x tab` and use Tab and Enter. This is deliberate: a letter typed while a pane or the band held the keyboard used to fire a button, and one of those wiped a long draft. For the same reason no pane the mod opens takes the keyboard on its own.

The only thing the mod ever puts in the prompt box is `/core-dump`, and it goes in at the cursor, never over what you typed. A slash command runs only from the start of an empty prompt, so with a draft in the box a toast reminds you of that.

## Wakes

While the session is idle, the mod checks once a minute and submits one short prompt when:

- a decision page of this session or folder gets its answer (it names the read command);
- a background seat's report landed more than two minutes ago and nothing has run since;
- ipc mail arrived, only with `mailWake` on, at most once per ten minutes, never quoting the body. Only mail the broker still lists as queued or delivered counts; mail it already put in front of the agent (surfaced) does not wake and does not add to the `✉` count. With an older broker that does not say, only mail that arrived after the mod switched on counts.

## Switches

`/config` rows, machine-wide: startOn (off by default), hygiene, continuity, tasks, fleet, wake, mailWake (off by default).

## If something looks wrong

- The status line shows context as used percent, the same way the statusline does. It says `gcc · nothing waiting` when every count is zero. Counts come from `python3 ~/.claude/scripts/goals/views/path.py --json` in the session's folder.
- `desk N` on the status line is the number of frontdesk cards in the answered state that you have not closed, read from `GET /api/waiting` on the port in `~/.frontdesk/port` (code in `hooks/desk.ts`). A true zero shows nothing. A problem shows in words: `desk: reading`, `desk: not running (no port file)`, `desk: not answering (timeout)` or `(bad reply)`. The poll runs once a minute and after each turn, never during one, whether or not the mod is on, and leaves one row per change in `~/.claude/logs/mods/gcc-desk-probe.json`. It only reads. The statusline shows the same number as `desk:N`, fed by the stats daemon.
- After a CLI update: `claude plugin validate`, `tsc`, `claude plugin test` on `~/.claude/mods/gcc-mods` (call the binary by path).

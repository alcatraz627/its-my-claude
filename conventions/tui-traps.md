---
brief: Every trap that has broken a terminal UI on this Mac, as symptom, cause and fix. Rows A1 to A29 are specific to this machine and fzf 0.75, B1 to B4 are general. Look a symptom up here before debugging a screen; lint.py findings name these rows.
triggers:
  - tool:tui/lint.py
  - phrase:"fzf bind"
  - phrase:"blank pane"
  - phrase:"blank screen"
  - phrase:"key does nothing"
  - phrase:"tui bug"
related:
  - conventions/tui-handbook.md
  - conventions/tui-screen.md
  - skills/shared/bash-gotchas.md
tier: 3
category: conventions
reader: agent
updated: 2026-12-23
stale_after_days: 180
---

# TUI traps: symptom, cause, fix

Reader: an agent whose screen misbehaves, or who is about to write binds.
`python3 ~/.claude/scripts/tui/lint.py FILES` finds A3, A4, A9 to A13, A15 to A18, A22, A24 and A29 by reading
the source. Build guide: [`tui-handbook.md`](tui-handbook.md). The screen most tools want:
[`tui-screen.md`](tui-screen.md).

| What you see | Look at |
|---|---|
| Nothing on the screen, or an empty list | A3, A10, A11, A22 |
| A key or a click does nothing, or the wrong thing | A13, A14, A22, A23, A26, A27 |
| Words cut, wrapped or in the wrong place | A12, A16, A21 |
| Fine in the test, broken for the owner | A10, A21, A22, A24, A28 |
| Unreadable colours | A7, A8, A24 |
| A message nobody saw | A17 |
| The list jumps to the top | A15, and F14 in the handbook |
| The top line or the preview is out of date | A29 |

The canonical home for "what breaks a TUI on this machine." Tier A is
account and macOS specific (the ones that actually bit), and Tier B is general.

| # | Trap | Symptom | Fix |
|---|------|---------|-----|
| A1 | `cat` is aliased to `glow`; other aliases leak | corrupted captured output, garbled test scaffolding | In any script use `command cat` / `head` / `printf` / `$(<file)`; resolve tools with `command -v`, never an alias. (→ [`bash-gotchas.md`](../skills/shared/bash-gotchas.md)) |
| A2 | bash 3.2 is what `#!/usr/bin/env bash` resolves to | `read -i`, `${v,,}`, `declare -A`, `mapfile` silently absent or error | No bash-4 features. For `read -i` prefill, show a `[default]` and accept Enter. (→ bash-gotchas.md) |
| A3 | alt-screen program (`gum`, nested `fzf`) inside `fzf execute(...)` | host screen blanks / garbles | `execute-silent` for non-interactive actions; for an interactive moment use `/dev/tty` `read` prompts or `become`, not a nested full-screen TUI. |
| A4 | unquoted `$SELF`/path in an fzf bind string | bind silently fails (`sh -c` word-splits on a space in the path) | `printf '%q'` the self-path; single-quote vars embedded in `--bind`/`--preview`. |
| A5 | a file path ending a line, then `.` | Ghostty swallows the dot into the link; path stops being clickable | Never end a line on `path.ext.`; follow with a space or word. (Stop-hook enforced.) |
| A6 | a prompt written to stdout instead of `/dev/tty` | the prompt text pollutes captured/piped output | Write prompts to `/dev/tty` (`tui_read_tty` does); keep stdout = the chosen value only. |
| A7 | `--nth` pointed at an ANSI-colored field | fuzzy match returns zero results | Color only the `--with-nth` display field; keep the `--nth` match field uncolored. |
| A8 | color gated on `-t 1` only | raw escapes leak into a redirected stderr (`2>log`) or a pager | Gate on **both** fds (`-t 1 && -t 2`); `colors.sh` does this. |
| A9 | `[ -r /dev/tty ]` as the interactivity test | `read </dev/tty` hangs/errors with no controlling terminal | Probe by *opening* it with `tui_have_tty` (subshell `exec 3</dev/tty`). |
| A10 | a helper file located with `dirname "$0"` | works from the source folder; once installed as a link on PATH, every callback fails and the screen opens blank | Follow the link before taking the folder (a `readlink` loop, or `cd -P`). Test by starting the tool through a link in another folder. |
| A11 | a feed, header or preview callback that fails | fzf draws an empty frame and says nothing: the list is empty because the command behind it died | Run the feed once BEFORE opening fzf, and print its error and exit 1 when it fails or prints nothing. Callbacks exit with their real status, never a blanket `exit 0`, and the script sets `pipefail`. |
| A12 | header or row text wider than the list column | fzf cuts it with `··`, and the cut part is usually the instruction | With a side preview the list is the narrow column. Keep header lines and rows under about 55 characters, or split the header over two lines. |
| A13 | reading one key inside `transform` or `execute-silent` | the box draws, the key is echoed and nothing happens until enter | fzf puts the terminal back in line mode a moment after starting the command. Poll and re-set one-key mode while waiting: `tuikit.read_key` does this. |
| A14 | a screen offers an action its current state cannot deliver | "changes as you go" while nothing is connected; the owner tries values and sees no effect | Check the precondition before opening the screen that depends on it, ask in a box, and refuse plainly when declined. Never rely on a status line to carry it. |
| A15 | `load:` used for a once-only action | the action repeats after every `reload`, and can loop | Use `start:` for anything that must run once. |
| A16 | `$(tput cols)` for the window size | answers 80 whatever the window is, because its output is captured | `stty size </dev/tty`, with `tput` only as the fallback when there is no terminal. |
| A17 | a message printed just before the screen redraws | the owner never sees it; an error looks like nothing happened | Put outcomes in a box (`tuikit.notice`) or the header. For plain prompts, wait for a key before returning. |
| A18 | the same helper written into each tool | two tools, two legends, two dividers, drifting apart | If it draws part of a screen, it belongs in `tuikit.py`. Import it; do not copy it. |
| A19 | `tui_confirm` (gum) called inside a `while read ... done <<<` loop | gum took its answer from the loop's input: the confirm returned "no" at once, the loop lost every remaining row, and the owner was asked only the first question | Fixed in `pick.sh` (`gum confirm </dev/tty`). Test: `bash ~/.claude/scripts/tui/pick.test.sh`. A tool that reads rows from stdin and also asks a question must read the answer from `/dev/tty`. |
| A20 | an fzf screen holds the mouse | the owner cannot drag to select text or click a link in the list or preview | Give keys instead: one that copies the item's whole text (`pbcopy`), one that opens its link (a short `--height` picker when there are several, which redraws cleanly, unlike a full-screen one, A3). List the links in the preview as OSC 8 hyperlinks as well. Example: `zterminal inbox`, keys `y` and `l`. |
| A21 | ⌘+ and ⌘− belong to the terminal; the tool never sees them | a bigger font leaves fewer columns and the screen wraps or clips | Redraw on resize and stay readable at 80 columns. Check with `smoke.sh` at 80 columns and wide. |
| A22 | the script is not executable | fzf runs it for every callback, each one fails without a word, and the first `reload` empties the list. It looks like a click or a key that "does not reach" the screen | `chmod +x`, and `lint.py` before anything else. Two hours went on this one (2026-12-23). |
| A23 | a tracked list (`--track`, `--id-nth`) reloaded often | keys pressed while the list loads are dropped, so moving feels broken | Refresh every 3 seconds or more, with a feed that takes well under 100 ms. |
| A24 | near-white or 256-colour greys as text, or fzf's own colours, on a light terminal | hints vanish and the lit row is a black bar | The basic colours from `tuikit`, dim for what steps back, and `--color` from `tuikit.look`, which asks the terminal. Look at `smoke.sh --image`: it writes a dark and a light picture. |
| A25 | the default gutter in fzf 0.75 | a bar beside every row, as if all were selected | `--gutter ' '`. |
| A26 | letters as keys while the find box takes typing | the first letter of a search runs an action | `--no-input`, `/` shows the box and unbinds the letters, escape clears, then hides it and binds them again. Copy the template's `/` and `esc` binds. |
| A27 | columns in `click-footer` | the click presses the key beside the one pointed at | They count from 1 without the footer's two-column indent. `tuikit.clicked` has it right. |
| A28 | a test that types before the list is there | the key goes nowhere, and the run fails or, worse, passes | `smoke.sh --until TEXT` waits for the text. A fixed pause fails on a busy Mac. |
| A29 | an action written after `reload(...)` while the list is tracked by id | it never happens: the header keeps saying "1 change, not saved" after a save, the preview is stale | Write the reload last: `clear-screen+transform-header(...)+refresh-preview+reload(...)`. Without `--id-nth` the order does not matter, so adding tracking to an old screen breaks it. |
| B1 | TTY left raw after a crash mid-prompt | terminal unusable after the tool dies | fzf/gum restore on their own; for a hand-rolled `read` after gum, `stty sane` on the way out. |
| B2 | no `SIGWINCH` redraw in a hand-rolled screen | layout corrupts on resize | Don't hand-roll, since fzf/gum handle resize. If you must, trap `WINCH` and redraw. |
| B3 | color leaking into a pipe | escapes in captured output | Always gate via `colors.sh`; honor `NO_COLOR`. |
| B4 | unbounded / slow / stdin-reading preview command | picker stalls or wedges per row | Bound the preview (`head`/`--line-range`), size-gate, and never read stdin or the network in a preview. |

(→ The macOS `find /tmp` symlink no-descent trap and the `perl` process-group timeout
gotcha live in [`bash-gotchas.md`](../skills/shared/bash-gotchas.md), and the hook
output-channel ceiling lives in [`hooks-tui-limits.md`](../features/hooks-tui-limits.md).)

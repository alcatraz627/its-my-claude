# Why terminal screens open blank or break, and how to test them

The traps that recur when a screen is built on fzf, with the fix for each. The
codes (A3 to A17) are the ones `tui-screens.md` points to. Then the ways to test
a screen with no live terminal, and the one check that catches the most common
defect: a screen that opens as an empty frame.

## The traps

| Code | Trap | Symptom | Fix |
|---|---|---|---|
| A3 | A full-screen program (a nested fzf, a styled prompt tool) run inside `fzf execute(...)` | The host screen blanks or garbles | `execute-silent` for non-interactive actions. For an interactive moment use a `/dev/tty` read prompt or `become`, never a nested full-screen program. |
| A4 | An unquoted self path inside a bind string | The bind silently fails, because `sh -c` splits on a space in the path | `printf '%q'` the self path. Single-quote variables embedded in `--bind` and `--preview`. |
| A6 | A prompt written to stdout | The prompt text lands in captured or piped output | Write prompts to `/dev/tty`. Keep stdout for the chosen value only. |
| A7 | `--nth` pointed at a field that carries color codes | Fuzzy matching returns zero results while the list renders fine | Color only the `--with-nth` display field. Keep the `--nth` field uncolored. |
| A8 | Color decided on stdout alone | Escape codes leak into a redirected stderr or a pager | Color only when both stdout and stderr are terminals. Honor `NO_COLOR`. |
| A9 | `[ -r /dev/tty ]` as the test for "can I ask the user" | `read </dev/tty` hangs or errors when there is no controlling terminal | Probe by opening it: `( exec 3</dev/tty ) 2>/dev/null`. |
| A10 | A helper file found with `dirname "$0"` | Works from the source folder. Once the tool is a link on PATH, every callback fails and the screen opens blank | Follow the link before taking the folder (a `readlink` loop, or `cd -P`). Test by starting the tool through a link in another folder. |
| A11 | A feed, header or preview callback that fails | fzf draws an empty frame and says nothing, because the command behind the list died | Run the feed once BEFORE opening fzf, and print its error and exit 1 when it fails or prints nothing. Callbacks exit with their real status, never a blanket `exit 0`. Set `pipefail`. |
| A12 | Header or row text wider than the list column | fzf cuts it with `··`, and the cut part is usually the instruction | With a side preview the list is the narrow column. Keep header lines and rows under about 55 characters, or split the header over two lines. |
| A13 | Reading one key inside `transform` or `execute-silent` | The box draws, the key is echoed, and nothing happens until Enter | fzf puts the terminal back in line mode a moment after starting the command. Poll and re-set one-key raw mode while waiting for the key. |
| A14 | A screen offers an action its current state cannot deliver | It says "changes as you go" while nothing is connected, and the user tries values and sees no effect | Check the precondition before opening the screen that depends on it. Ask in a box, and refuse plainly when declined. A status line alone does not carry it. |
| A15 | `load:` used for a once-only action | The action repeats after every `reload` and can loop | Use `start:` for anything that must run once. |
| A16 | `$(tput cols)` for the window size | Answers 80 whatever the window is, because its output is captured | `stty size </dev/tty`. Use `tput` only as the fallback when there is no terminal. |
| A17 | A message printed just before the screen redraws | The user never sees it, so an error looks like nothing happened | Put outcomes in a box or the header. For plain prompts, wait for a key before returning. |

Two older traps still matter on a Mac or a minimal Linux. `#!/usr/bin/env bash`
may resolve to bash 3.2, which has no `declare -A`, `mapfile`, `${v,,}` or
`read -i`, so write to the oldest bash. And a preview that is unbounded, slow or
reads stdin or the network stalls the picker for every row, so bound it with
`head` or `--line-range` and size-gate large files. A hand-rolled `read` after a
styled prompt should end with `stty sane` on the way out.

## Testing a screen with no live terminal

fzf cannot be driven headless, but nearly everything under it can. Make the
picker only gather and delegate, then test the parts.

1. **Call the hidden verbs directly** and assert the output
   (`mytool --__feed`, `mytool --__header statefile`). They are plain functions
   of their arguments.
2. **`fzf --filter=QUERY`** runs the matcher with no screen. Assert that a query
   finds a row, and that a typed path passes through (`--print-query`).
3. **Stub the self path.** `MYTOOL_SELF=/path/to/stub` lets a test assert that
   the tool calls the core with the right arguments, and that cancel calls
   nothing.
4. **Make prompts testable** by reading from a source that an environment
   variable can override (`${MYTOOL_IN:-/dev/tty}`), so a test pipes the answer.
5. **For the live-only parts** (the drawn pane, a styled widget), drive a real
   pseudo-terminal from Python's `pty` module. It is more reliable than `script`,
   whose stdin forwarding is flaky. What no test proves, mark `UNCONFIRMED` and
   hand the user the command to try.

## The blank-screen check: before calling any screen done

An empty frame on open is the most repeated defect in tools like this. It has one
shape: a callback fails, fzf has nothing to draw, and no error reaches the
screen. It passes every headless test above, because those call the callbacks
from the source folder with the builder's own paths. The user starts the tool by
the name on PATH.

So the check is run by the installed name, in a real terminal, and the screen is
read back. With tmux on the user's machine:

```bash
tmux new-session -d -s chk -x 100 -y 30 'mytool'
tmux capture-pane -t chk -p
tmux kill-session -t chk
```

Hand the user those lines, with the word a healthy main screen must contain. A
screen is done when all of these hold:

1. The captured text of the main screen, started by the installed name, shows
   the expected words.
2. The same holds for every screen a key opens (a picker, a history, a prompt).
   Send keys with `tmux send-keys -t chk j Enter` before capturing.
3. Breaking the tool on purpose (point its helper at a missing file) gives a
   plain error and a failed check, never an empty frame. This proves A11 is
   closed.
4. The captured screen was read: nothing cut with `··`, and every key in the
   legend is there.

The capture reads text, so color stays unverified. Say so, or ask for a
screenshot. In claude.ai, where the tool cannot run on the user's PATH, say
`UNCONFIRMED: not run by its installed name` and hand over the lines above.

A concrete case: a tool passed 14 tests and a full scripted walkthrough, all run
by its source path. Installed as a link on PATH, its helper was looked for beside
the link, and on first use the user got an empty frame (A10 and A11 together).

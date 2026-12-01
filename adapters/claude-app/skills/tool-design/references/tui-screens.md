# Terminal screens with fzf: the blueprint, the patterns, the screen shape

For a tool the user starts at a prompt and drives with keys: a launcher, a
settings screen, a picker that acts on what it picks. `tui-design.md` says when
fzf is enough. This file says how to build the screen so it does not open blank,
mangle a path with a space in it, or lose the user's place. The traps themselves
are in `tui-failure-modes.md`, referred to below by their code (A3, A11 and so
on).

fzf already is a terminal runtime. Built on it, a tool inherits the alternate
screen, saving and restoring the terminal, Ctrl-C recovery, cursor handling and
resize. So the pieces to write are the data, the preview and the actions, and
nothing about drawing.

## The blueprint: the tool re-runs itself for fzf's callbacks

The tool calls itself for fzf's feed, preview and action, through hidden
`--__` verbs. The callbacks stay plain functions of their arguments, stay out of
`-h` and shell completion, and can be tested with no terminal.

```bash
#!/usr/bin/env bash
set -euo pipefail
# SELF is overridable for tests and ALWAYS %q-quoted into bind strings. An
# unquoted path word-splits under sh -c and breaks on a space in the install dir.
SELF="${MYTOOL_SELF:-$(command -v mytool || printf '%s' "$0")}"

feed()    { ls -1; }                       # define the callbacks BEFORE the case
preview() { head -n 60 -- "$1" || true; }  # a preview always exits 0 and is bounded
act()     { : "do the thing with $1"; }    # or the re-run dies "feed: command not found"

case "${1:-}" in                           # hidden callbacks, dispatched first
  --__feed)    shift; feed "$@";    exit 0 ;;
  --__preview) shift; preview "$@"; exit 0 ;;
  --__act)     shift; act "$@";     exit 0 ;;
esac

main() {
  # Degrade BEFORE fzf, never inside it: no fzf or no terminal means plain text.
  if ! command -v fzf >/dev/null || [ ! -t 1 ] || [ ! -t 0 ]; then
    "$SELF" --__feed; exit 0
  fi
  # Run the feed once first, so a dead feed is an error and not an empty frame (A11).
  "$SELF" --__feed >/dev/null || { echo "mytool could not start" >&2; exit 1; }
  local q; q="$(printf '%q' "$SELF")"      # the load-bearing quote (A4)
  "$SELF" --__feed | fzf --ansi --height=80% --reverse \
    --preview "$q --__preview {1}" \
    --bind "ctrl-r:reload($q --__feed)" \
    --bind "ctrl-x:execute-silent($q --__act {1})+reload($q --__feed)"
}
main "$@"
```

Three rules are built in. `printf '%q'` quotes the self path (A4). The bind
action fits the job: `execute-silent` is fire and forget, `execute` runs inline
and returns to the list, `become` hands the whole terminal over (A3). And the
tool degrades before fzf starts.

## Colored list, clean value

Emit each candidate as `key<TAB>display`, where `display` may carry color. fzf
renders the color (`--ansi`), searches only the display (`--with-nth=2
--delimiter=$'\t'`), and the tool reads back the clean key with no color codes to
strip. Match on an uncolored field only (A7). In a preview, slice the key with
`cut -f1`. Where candidates exist and the user may still want something new, show
the candidates and accept the typed query when nothing matches (`--print-query`).

## Patterns worth copying

| Pattern | Use it when | How, and the trap it avoids |
|---|---|---|
| Question in a floating box | Confirming a save, a drop, a quit with unsaved work | `key:transform(self --__flow step)`. The callback draws a bordered box with the question and the key choices over the live screen, reads one key, acts, and prints the next fzf actions (`clear-screen+reload(...)` or `abort`). No screen switch. Reading a single key needs care (A13). |
| Headings in the list | More than about eight rows | Emit heading rows with a key that is no item (`group:name`) and make every action ignore that prefix. Start the cursor on row 2. |
| Fixed-shape preview pane | Any pane the person compares across rows | A title, then the same three labelled lines for every row, then dividers in the same order everywhere. A line that appears only sometimes makes rows impossible to compare, so show it always and dim it when it says nothing. |
| Key legend footer | Every screen | A `--footer` of aligned key cells: green for keys that keep, amber for keys that drop or undo, cyan for the rest. Three cells per row fits the list column. Every key in the legend is bound, and a test asserts both directions (every legend key is bound, every bound key is in the legend). |
| Try on move, undo on escape | Choosing a value with a visible effect | In the value picker: `focus:execute-silent(self --__try KEY {1})+refresh-preview`, `start:pos(current)` so opening changes nothing, and on abort re-apply the value that was showing. Trying is never saving. |
| Keep the place across `become` | A row opens another full screen and returns | Return with `exec self --at KEY` and `start:pos(index of KEY)`. A list that reopens at the top after every edit reads as broken. |
| Drawn preview of what text cannot show | A setting whose effect is outside the terminal's text (an icon, a title bar, a screen edge) | A small "what it changes" section: half-block pixels for an image (two pixels per cell), box-drawing for a window. Best effort: draw nothing when it cannot be drawn. |
| Live option toggles | Adjustable options mid-browse | `execute-silent(mutate statefile)+reload(feed)+transform-header(header)` gives no modal and no flicker. Keep state in a `mktemp` file passed as an argument, not a global, so callbacks stay pure. Clean it in an EXIT trap. |

The box, the legend, the title and the section divider are small drawing
functions. Write them once in one helper file and share it. Copied into each
tool they drift apart, and two tools end up with two legends and two dividers.

## The list-and-preview screen: one shape for every tool

A screen that lists things on the left and shows the highlighted one on the right
is the default shape for any tool with more than a few settings or items. Build
every one the same way, so the user learns it once.

```
 one line of state, under 55 characters      │ name of the highlighted row
 GROUP HEADING                               │ ──────────────────────────────
   row           value          not saved    │ label     value      (always
   row           value                       │ label     value       these
 GROUP HEADING                               │ label     value       three)
   row           value                       │
 ─────────────────────────────────────────── │ ── SECTION ───────────────────
  enter change   u  put back   h  history    │ what the row changes, drawn
  s     save     x  drop all   q  quit       │ ── SECTION ───────────────────
```

Each rule below was a defect before it was a rule.

1. **Logic in a helper, the shell only draws and asks.** The helper answers one
   word per step (`rows`, `header`, `detail KEY`, `try KEY VALUE`, `flow save`).
   Every step is then testable with no terminal, and the screen is a thin `fzf`
   call over them.
2. **The top line is the state**, in one short sentence under about 55
   characters (A12). It changes after every action (`transform-header`).
3. **The list is grouped** and each row is `label  value  marker`. The marker is
   a short word, never a sentence. The detail belongs in the pane.
4. **The pane has a fixed top**: a title, then the same three labelled lines for
   every row, then section dividers in the same order everywhere.
5. **The footer is a legend**, and every key in it is bound. A test asserts both
   directions.
6. **Questions are boxes over the screen**, never a new screen. Anything lasting
   needs a yes from a key press. With no terminal to ask on, the answer is no.
7. **Trying is not saving.** Keep `saved` and `draft` as separate files, show the
   draft live, and write `saved` only on a yes. Keep every save in a history,
   starting with the state before the tool first ran, so there is always a way
   back.
8. **Never rewrite a config the user maintains.** Add one include line once, on
   a yes, after a backup, and keep the tool's values in the tool's own file.
9. **A precondition is checked before the screen that needs it** (A14).
10. **The place is kept** when a row opens another screen and returns.

The flow callback and its binds, as a skeleton:

```bash
# in the tool: one word from the helper becomes what the screen does next
--__flow) word=$(helper flow "$2" "$3")
  case "$word" in
    refresh) printf 'clear-screen+reload(%s --__rows)+transform-header(%s --__header)+refresh-preview' "$q" "$q" ;;
    redraw)  printf 'clear-screen' ;;
    abort)   printf 'abort' ;;
    edit\ *) printf 'become(%s --__screen edit %s)' "$q" "${word#edit }" ;;
  esac ;;

fzf --ansi --no-input --reverse --height=100% --delimiter=$'\t' --with-nth=2 --sync \
  --header "$(helper header)" --footer "$(helper keys)" \
  --preview "$q --__detail {1}" --preview-window "right,58%,border-left" \
  --bind "start:pos(${start:-2})" \
  --bind "enter:transform($q --__flow enter {1})" \
  --bind "s:transform($q --__flow save)" \
  --bind "q:transform($q --__flow quit),esc:transform($q --__flow quit)"
```

Keymap defaults: vim `hjkl`, `/` to filter, `q` and Esc to quit, `?` for help,
lowercase keys safe and uppercase or Ctrl keys destructive. Arrow keys, typing to
filter, Enter and Esc already behave the same on every fzf screen, so do not
rebuild navigation.

## Limits to say out loud

Live-updating meters and true multi-panel layouts are outside what fzf does. Do
not fake them inside it. Use tmux panes, or move to a local dashboard
(`dashboard-tools.md`). A tool that cannot render color or a drawn preview in the
sandbox should say so and give the user the command to see it.

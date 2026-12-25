---
brief: How a Mac app and a command line tool that do the same job stay one tool. Who owns facts, actions and refusals, the JSON between them, one kept result, one lock, and the tests on both sides. Read before building an app over a command, adding a command to an app, or giving a command a screen.
triggers:
  - topic:mac-apps
  - topic:cli
  - topic:tui
  - phrase:"app over a command"
  - phrase:"app and cli"
  - phrase:"contradict the cli"
related:
  - features/mac-apps/README.md
  - conventions/cli-tui-standard.md
  - conventions/tui-handbook.md
  - features/mac-apps/copy.md
tier: 3
category: features
reader: agent
updated: 2026-12-25
stale_after_days: 180
---

# One tool, several faces

Reader: an agent building a Mac app, a terminal screen or a phone page over
something a command also does. Owner, 2026-12-25, on Space and Convert: "ensure
it doesn't fight or contradict the underlying cli too".

The test: the owner does a thing in the app, then asks the terminal, and reads
the same names, the same numbers and the same refusals.

```
            ┌───────────── the command ─────────────┐
            │ facts · rules · refusals · the action │
            │ one kept result · one lock            │
            └──────┬─────────────┬────────────┬─────┘
              JSON │        JSON │       text │
              ┌────▼───┐   ┌─────▼────┐  ┌────▼─────┐
              │ window │   │ fzf list │  │ a prompt │
              └────────┘   └──────────┘  └──────────┘
        a face adds arrangement, never a fact or a rule
```

## Which half owns it

| Thing | Owner | The other half |
|---|---|---|
| What exists, how big, how old, what it is called | The command | Shows it |
| Whether an action is allowed, and why not | The command | Shows the refusal in the command's words |
| Doing it, above all deleting or overwriting | The command | Runs the command |
| Order, grouping on screen, colour, pictures, search | The face | Has its own |
| A figure only a running app can have (live sensors, a history) | The app | The command asks the app's binary: `sys-monitor --json` |

Pick one owner for each fact and write it in the app's `AGENTS.md`. An app may be
the owner; two owners is the defect.

## Rules

1. **A gap is fixed in the command.** When the app needs something the command
   lacks, add it there with a test. A rule written in Swift is a rule the
   terminal breaks.
2. **The JSON is a contract.** A `schema` number, written down beside the command
   (`contract.md`). A new key keeps the number; a removed key or a changed meaning
   raises it. The app says "Needs a newer <command>" for a number it does not know,
   and shows no half-read figures.
3. **Units and identity travel in the JSON.** Bytes and epoch seconds as numbers
   with the unit in the key, an `id` that never changes, a `name` for people. The
   app never parses a printed size, a table or a colour.
4. **Not read is not zero.** A figure that could not be read is `null` with a
   reason (`no access`, `tool missing`), and the face shows which.
5. **A refusal is data.** `{"ok": false, "code": "in-use", "message": "...", "fix": "..."}`.
   The app switches on `code` and prints `message`; it never matches the text.
6. **What the command can do is asked, not copied.** `--capabilities` lists the
   verbs, formats and missing helpers. A format added to the command shows in the
   app with no new build.
7. **One kept result.** A slow scan is stored once, with its time, by the command.
   Both faces read that file, so they never show two numbers. A delete never
   trusts it: the command looks again first.
8. **One lock, held by the command.** The second caller is refused with who holds
   it, whichever face it came from.
9. **Every action shows its command,** ready to copy, exactly as it will run. It
   teaches the terminal, and it makes a difference between the two visible.
10. **Confirm once.** The app asks in its own window and passes `-y`. The command
    still refuses what is never allowed; `-y` answers a question, it lifts no rule.
11. **Progress is lines.** One JSON object a line on stdout, flushed, the last one
    marked as the end. A stream that ends without it is a failure, not a short list.
12. **Cancel leaves nothing half done.** The app sends SIGTERM to the one process it
    started and waits; the command removes its partial file and gives the lock back.
    A shell script that starts Python or ffmpeg dies alone and the child writes the
    file seconds later: `exec` the child, or trap and forward the signal.
13. **The free name is taken at the end, not checked at the start.** Place the finished
    file with a call that fails when the name exists (`os.link`, `ln`, exclusive create),
    then try the next name. A check before a slow job loses the file that appeared meanwhile.
14. **`outputs` holds only what this run made.** Never a folder that was there before:
    an app's Undo deletes that list.
15. **The first frame comes from the stream.** What a screen needs before the first row
    (the disk's size, the group names) is the command's first line, or the app will
    compute its own.
16. **A filtered list has no button for the whole.** With a search on, "Clear group" acts
    on more than is shown: hide it.
17. **One unit, the one macOS shows.** Sizes count 1000, as Finder does, in the command and
    the app: people compare them with System Settings.
18. **A key says which side it describes.** `info` for the input and a separate key for
    the result; one word for both puts the old size under the new file.
19. **No behaviour hides in `--json`.** What the app needs is a named flag
    (`--offline`), shown in the command it copies. Otherwise the copied line and the
    run differ.
20. **A fix says what it costs.** `fix` carries marks such as `network` and `replaces`,
    so a face can ask first without matching flag names.
21. **A new loss is shown on the file it happened to.** The answer's own `fidelity`
    wins over the worst case listed for the pair.

## Running it from an app

| Trap | Do |
|---|---|
| An app opened from Finder has a bare `PATH`, without Homebrew or `~/.local/bin` | Find the command at known places plus a setting, and pass it a full `PATH` |
| A command that waits for a terminal never ends | Close stdin; give each call a limit (`KitCommand` has one) |
| File names with spaces, a leading dash or a newline | An argument array, never a shell string, and `--` before names |
| Variables from the shell profile move caches and tools, and an app from the Dock has none of them | Run it through a login shell (`zsh -lc 'exec "$0" "$@"'`), with the arguments passed as arguments |
| The command is not installed | One screen with the install line, not empty lists |
| A child started from a background queue inherits blocked signals, so SIGTERM does nothing | Reset the signal mask and handlers when starting it; test Stop from the app, never only from a shell |
| macOS grants folder access to the app, not to the terminal | The command reports what it could not read; the same scan may see more from one face, so the kept result says which program made it |

## Tests, on both sides

| Side | Test |
|---|---|
| Command | The JSON has every key in `contract.md`, with its type; a refusal under `--json` is an object |
| App | Its self-test decodes a real run of the installed command, not a saved sample, in a made home with its own state folder and stand-in tools |
| App | Drawn once from the real kept result, looking only: made-up data hides the gaps of real data |
| Both | The number shown for each item equals the command's at the same moment |
| Both | A clear from the app while the terminal clears is refused, and the other way round |
| Command | `--dry-run` and the real run agree: same outputs, same refusal, same loss (a read-only folder, a dangling link, a folder with the output's name) |
| Command | Every fix it offers is run with its `args` and works |
| Command | Its own process id is stopped half way: ten seconds later there is still no file |
| Command | A pair is tested with what travels with the file: a document with a picture, a table with long numbers |
| App | The picture folder is emptied before a picture run: with the screen locked a capture fails quietly and old pictures pass for new |
| App | A test copy started with `open -j` counts as hidden and ignores its close button until `unhideWithoutActivation()` |
| App | With the command missing, too old, slow, and killed half way: a picture of each |

## Giving a command a screen

A terminal screen is a face too. It calls the command's own verbs with `--json` or
`--plain`, and an action key runs the verb a person would type
(`conventions/tui-handbook.md` section 11). When the same list exists in an app, use the
same group names, the same order and the same words for a state in both.

## Where it is done

| Pair | Owner of the facts |
|---|---|
| sys-monitor's Safeguard section and `zrecover` | `zrecover`; the app passes choices to it and stops nothing itself |
| csync's phone page and `sys-monitor --json` | The app; contract in `~/Code/Claude/sys-monitor/docs/19-phone-contract.md` |
| Space and `zreclaim` | `zreclaim`; contract in `~/.claude/scripts/zreclaim/contract.md` |
| Convert and `zmedia`, `zconvert`, `zdoconvert` | The commands; one answer shape in `~/Code/Claude/its-my-config/shell/zcmd/lib/convreport.py` |

---
brief: The owner's standard for command-line and terminal-UI tools (the z- family in zcmd and anything like it), written as rules with a reason, a real snippet and a check each, ending in a 79-row audit checklist whose commands run as copied and which says which rows a machine already checks. Load it before building, reviewing or auditing a CLI or TUI.
triggers:
  - topic:cli-standard
  - topic:cli-audit
  - topic:zcmd
  - tool:zcmd
  - phrase:"cli standard"
  - phrase:"audit a cli"
  - phrase:"audit this tool"
  - phrase:"tui standard"
related:
  - conventions/tui-handbook.md
  - conventions/cli-help-design.md
  - conventions/tui-design.md
  - features/mac-apps/README.md
tier: 2
category: conventions
updated: 2026-12-03
stale_after_days: 120
---

# CLI and TUI standard, with an audit checklist

Reader: an agent building, reviewing or auditing one of the owner's command-line
or terminal-UI tools, mostly the z- family kept in
`~/Code/Claude/its-my-config/shell/zcmd/tools` (zterminal, ztrash, zfind,
zconvert, zap, zreclaim, zrecover, download, memhog, vg).

This is the CLI and TUI sibling of the Mac app checklist (`features/mac-apps/verify.md`
"The floor checklist", `features/mac-apps/design.md` "Translucency", and the
`features/mac-app-*.md` pages). It does not repeat the
other three documents. It links to them and fills the gaps between them. Where
this page and `STANDARD.md` or `cli-help-design.md` disagree, they win. The two
places this page adds to them are named where they occur (the colour gate in
section 4, the environment variable spelling in section 2).

| Document | What it owns | Machine-checked? |
|---|---|---|
| `~/Code/Claude/its-my-config/shell/zcmd/docs/STANDARD.md` | the family rules: help shape, reserved flags, streams, names, hidden verbs | mostly, by `tests/standard.test.sh` and `tests/standard_check.py` in the same folder |
| `conventions/cli-help-design.md` | how help looks, pipe mode, destructive-tool safety, source versus render, the one printer, file and registry robustness | no |
| `conventions/tui-handbook.md` | the fzf-app blueprint, the library in `~/.claude/scripts/tui/`, and beside it `tui-screen.md` (the list-and-preview screen) and `tui-traps.md` (symptom and cause, A1 to B4) | partly, by `tui/lint.py` and `tui/smoke.sh` |
| this page | the whole tool, front to back, as one checklist a person or agent can run | rows marked in the last column |

For most tools in the manifest, the family test checks the three help
spellings, the first line, 40 lines, no colour when piped, bold white titles,
an unknown flag exiting 2, `-V`, reserved flags, help with no `~/.claude`, the
`examples` page and its flags, the colour marker in the main file, and the
manifest sentence. A green `standard.test.sh` therefore says the front door is
tidy. It says nothing about whether the screens open, whether state is safe, or
whether the tests enter the way the owner does. Most of this page is about
those. The family test also has holes of its own (see "Known gaps" at the end).

Lived case that shaped the checklist: on 2026-12-03 `zterminal` passed all 16
family checks, 21 inbox tests and 22 look tests, and `zterminal look` still
exited with "could not start", because the family's own unknown-flag guard
refused the tool's hidden `--__rows` verb (audit report linked at the end).

## Find, extend or add a tool

The tools stay separate, and `zcmd how` is the one way in. It takes plain words
("who owns this port") and names the command, or the closest ones. `--json` for
scripts.

A question is not a build order. "Can X do this, or do we need a new tool?" gets an
answer and what the tool would cover, and nothing is built until the owner says so.

Before writing a script for the owner, or a third throwaway script for the same job:

1. Run `zcmd how "THE JOB"`. If a command does it, use it, and say its name in the
   reply so the owner learns it.
2. If one nearly does it, extend that one.
3. If none does, a new one may be worth it.

| Extend a tool when | Add a new one when |
|---|---|
| It already owns the thing: files are `zfind`, cards are `zdesk`, processes are `zap`, reminders are `zterminal inbox` | No tool owns the thing |
| The new part is a verb or a flag on it | Its job fits one sentence with no "and" |
| The help still fits its 40 lines | The job came up three times, or the owner asked |

**Suggest, never build unasked.** One line at the end of the reply, with the command
as it would be typed and what it would replace: "Third script this week for duplicate
files. `zfind dupes` would do it. Want it?" Suggest a job once; with no answer, file it
with `propose.sh add` and drop it. A one-off job gets no suggestion.

A new or extended command gets a row in `zcmd/jobs.tsv` with three or four ways a
person would ask for it. Without the row, `zcmd how` cannot find it.

## 1. Identity and help

Every tool answers `-h`, `--help` and `help` with the same text and exit 0.
The first line is `name: purpose`. The page fits 40 lines, with the rest
behind `help VERB` and `tool examples`. Descriptions sit in one straight
column, because the owner scans for the right line and a ragged column hides it.
Each verb answers `-h` too, so nobody has to guess which level the help lives at.
Aliases are listed once. `-V` prints `name X.Y.Z`, and the version is written in
one place.

Why: help is the only documentation that is always on the machine and always in
sync with the tool the owner is holding.

A tool made by `zcmd add` gets all of this from the shared printers (`vg` was
made this way but is not in the manifest yet, so no family check runs on it):

```bash
# tools/vg:11-16, 43-44
set -uo pipefail
. "${ZCMD_LIB:-$HOME/.zcmd/lib}/z.sh" || { echo "vg: missing ~/.zcmd/lib/z.sh (run zcmd install)" >&2; exit 1; }
z_init vg 0.1.0
Z_ACCEPT="-h -V -q --dry-run"
z_help_word "$@" && { help; exit 0; }
```

The column is kept by `z_row` and `z_ex` (`lib/z.sh:73-83`) using `Z_COL`. A
tool that prints its own rows with `printf '%-30s'` (zterminal `row()`, line 21)
pushes any longer command past the column, and nothing in the family test
notices. Use `z_row`, or widen `Z_COL` to the longest left-hand text.

Check: rows 1 to 8.

## 2. Naming and verbs

A general tool is `z` plus a plain word. `claude-*` is for Claude
infrastructure. `download`, `memhog` and `tailscale` keep their old names. A
verb tool takes its verb as the first plain word. Hidden verbs that fzf or a
test calls back into are `--__name`, never in help, never in completions, at
the top level or under any verb. A callback that a person can type by its plain
name (`inbox rows`, `inbox detail`) and that help lists is not hidden.

Environment variables are the tool's name in capitals, then `_THING`
(`ZCONVERT_PY`, `ZTRASH_DIR`, `ZTERMINAL_INBOX_FILE`). `STANDARD.md` writes this
as `Z<TOOL>_<THING>`, which reads like a double Z, and its own example
`ZCONVERT_PY` settles it. A tool whose name has no leading z keeps the old
prefix (`download` uses `ZCMD_DOWNLOAD_HISTORY`).

Why: one naming scheme means the owner can guess a command, and a hidden verb
that looks like a flag cannot be confused with something to type.

`zcmd add` refuses a name that shadows a real command on the full PATH
(`cli-help-design.md`, "Don't let a tool shadow the binaries it depends on").

Check: rows 9 and 10.

## 3. Flags and arguments

Reserved flags keep one meaning in every tool: `-h -V -y -n -q -v -i -o -O -0
--json --plain --dry-run --force`. A tool never reuses one, even when it does not
offer the real meaning. `-n` is a count and takes a number. A different idea gets
a different flag. The table lives in `STANDARD.md`, and as code in `lib/z.sh:107-125` too.

An unknown flag stops the command and exits 2, after the first word as well as
before it. Never drop a mistyped flag and carry on, and never fold it into the
data.

```bash
# lib/z.sh:64 and tools/vg:50-51
z_unknown() { z_usage "unknown option: $1"; }
-?*) if z_common "$@"; then shift "$Z_SHIFT"; continue; fi
     z_unknown "$1" ;;
```

The trap that bit zterminal: a guard that refuses every dash word before a verb
runs will also refuse the tool's own hidden `--__verb` calls, because the tool
runs itself with them. Test the guard and the hidden verbs together (row 14).
The family test (`standard.test.sh:113-122`) checks one read-only verb per tool,
so a second verb with a different parser is invisible to it (row 13).

Why: a dropped flag turns "do this safely" into "do this", with exit 0.

Check: rows 11 to 15.

## 4. Output

Data goes to stdout. Notes, progress, the echoed command, prompts and errors go
to stderr, so `tool | other` gets data only. Piped output has no escape codes.
Colour is on only when both stdout and stderr are terminals and `NO_COLOR` and
`TERM=dumb` are unset (`z_palette`, `lib/z.sh:23-41`, and handbook trap A8).
`STANDARD.md` names the fds and `NO_COLOR` but not `TERM=dumb`; `z.sh` and
`cli-help-design.md` (pipe mode) include it, so this page does too. A listing
that is likely to be piped offers `--json`, never coloured. Exit 0 for
success, 1 for failure, 2 for something typed wrong, in helpers as well as the
main script (a Python `sys.exit("message")` exits 1, so a usage error there needs
`sys.exit(2)` after printing). Section titles are bold white, commands cyan,
flags green, notes dim.

Python helpers cannot source `z.sh`. They carry their own small colour gate
with the same rule, and they say why. Any helper that prints rows (row 72)
copies the `Printer` class from `~/.claude/scripts/tui/printer.py` (the one
printer, `cli-help-design.md`) and gates it the same way, so the look is decided
in one place:

```python
# the shape to copy; zterminal-inbox.py:38 lacks it
# z-handroll: Python cannot source lib/z.sh; same gate: both fds are terminals, NO_COLOR and TERM=dumb unset.
USE_COLOR = (sys.stdout.isatty() and sys.stderr.isatty()
             and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb")
B, D, C = ("\033[1m", "\033[2m", "\033[36m") if USE_COLOR else ("", "", "")
```

The fzf feed and preview verbs (`--__feed`, `--__rows`, `--__detail`) are the one
exception: they always carry colour, because fzf runs with `--ansi` and its feed
is a pipe. Mark them `z-handroll`, and test that a piped feed still has escapes
(row 17). Stripping colour from the pipe strips it from the screen.

Output that may be saved to a file (reports, generated docs) is source by
default. The rendered form (boxes, indents, padding) needs an explicit
`--render`, and `tool > file` never saves it (`cli-help-design.md`, "Source vs
rendered output").

Why: the owner and the agents pipe these tools into `rg`, `jq` and files, and one
stray `ESC[36m` breaks the next tool in the chain.

Check: rows 16 to 22, 71 and 72.

**When an app or a page reads the tool**, its JSON is a contract: a `schema` number, units in the
keys, `null` with a reason for what could not be read, and refusals with a `code` that never
changes. The tool also owns the kept result and the lock. `features/mac-apps/app-and-command.md`
has the rules and the tests for both sides.

## 5. Interactive screens

A screen is a thin `fzf` call over plain commands. Build it from
`~/.claude/scripts/tui/` (`new-screen.sh`, `pick.sh`, `tty.sh`, `tuikit.py`) and
follow handbook section 11: logic in a helper, the top line is the state, the
list is grouped, the pane has a fixed top, the footer is a legend and every key
in it is bound, questions are boxes, trying is not saving, the place is kept.
Hidden `--__` verbs feed it, so every step runs without a terminal.

Rules that decide whether the owner ever sees the screen:

1. Run the feed once before opening fzf and say so plainly when it fails
   (trap A11). `screen_ready` in `tools/zterminal:36-44` does this well: it runs
   the feed, and on failure or empty output prints "NAME could not start" with
   the error and returns 1.
2. With no terminal, or no fzf, print plain text and return. Nothing waits for
   input (`[ -t 0 ] && [ -t 1 ]`, `tui_have_tty`).
3. Run `tui/smoke.sh -- TOOL` for the main screen and one `--keys` step for each
   screen a key opens, always by the installed name, and `tui/lint.py` on every
   file. Both are required by the handbook (section 5) and enforced by a Stop gate
   in this account.
4. A key that calls a helper shows the helper's failure. In an fzf bind a failed
   `execute-silent` leaves nothing on screen (trap A17), so a screen key whose
   helper exits non-zero puts the reason in the header or a box.

An empty list shows a row that says what to do next, not a blank pane
(`zterminal-inbox.py:489-491`). Header and row text stay under about 55
characters (A12).

Keys, tabs and themes, from the Mac checklist's "Quitting", "Main window" and
"Tests" rows:

- Every screen leaves on `q`, `esc` and Ctrl-C and shows `?` for its keys
  (handbook section 8 and F4). Lowercase keys are safe, UPPER or ctrl keys
  destroy. Quitting asks first only when it would lose something.
- A screen with more than one view (tabs, a filter, a history) names the current
  one in the top line and keeps the place when a row opens another screen and
  returns (F14), so a list never reopens at the top after an edit.
- Look at every screen on a dark and on a light terminal background. Bold white
  titles and dim notes are the family look, but a state that is unreadable on
  light, or that carries meaning in colour alone, is a defect. `smoke.sh` reads
  text only, so say "colour not looked at" when you did not.

Why: an empty frame with no message is the most repeated defect in tools built
here, and it passes every headless test.

Check: rows 23 to 30 and 61 to 63.

## 6. Safety

- A destructive or lasting action asks through `tui_confirm`, which answers no
  when there is no terminal. An ordinary change asks at a terminal and needs `-y`
  without one. A dangerous one refuses without `-y` even at a terminal, so a
  stray key cannot pass it. `ztrash` is the reference:

  ```bash
  # tools/ztrash:692-693
  tui_confirm "Permanently delete $what? This cannot be undone." \
    || { z_say "cancelled, nothing deleted"; exit 1; }
  ```
- A picker whose Enter destroys something matches exactly, not fuzzily. fzf's
  default scattered `python` across 136 rows where 10 were real; `fzf --exact`
  fixes it, and fuzzy is the opt-in (`zap` is the reference).
- Before a bulk destroy, print the count and the ids it will touch, then ask.
  A confirm that says only `[scope: group]` hides how many die. Any computed
  value that can mean "all" (a pgid of 0 or 1, an empty glob, a blank id) gets a
  floor check before it reaches the API (`tools/zap:45-52`).
- `--dry-run` shows every step and changes nothing, and a test proves the file is
  still there afterwards (`tests/ztrash.test.sh`, "dry run deletes nothing").
- Never hang headless. Probe the terminal by opening it, and bound every read:
  `download` uses `( exec 3</dev/tty )` and `read -t 120` (`tools/download:227-237`).
- `trash`, never `rm`. A tool that shells out to `ps` or `lsof` front-loads
  `PATH=/bin:/usr/bin:/sbin:/usr/sbin` (`tools/zap:30`).
- Never run stored text unseen. If a tool runs a command that another writer
  (a scheduled job, an agent) could have stored, it shows the command and asks,
  or it only runs text the person typed.
- A change to a file the owner keeps (a shell rc, an app config) is one added line,
  after a backup, on a yes, and the tool's own values live in the tool's own file.
  `zterminal look connect` is the reference (`zterminal-look.py:704-717`).
- Refuse with a pointer, not a flat error: name the conflict and the safe
  alternative (`cli-help-design.md`, safety section).

Why: these tools delete, kill and edit config. The guard must hold when the person
is half asleep, and when an agent is the one typing.

Check: rows 31 to 36, 69 and 70.

## 7. State and config

State lives under `~/.local/state/zcmd/` (a tool with several files uses its own
subfolder there), never inside a synced repo. This follows `STANDARD.md`.
Every path a tool reads or writes can be overridden by an environment variable
named as in section 2, because that is how a test avoids the owner's real files:

```bash
# tools/download:27
HIST="${ZCMD_DOWNLOAD_HISTORY:-${XDG_STATE_HOME:-$HOME/.local/state}/zcmd/download-history.tsv}"
```

Files are replaced whole: write a temp file in the same folder, then rename. A
read-modify-write that another process can also do holds a lock for the whole
read-to-rename span:

```python
# tools/zterminal-inbox.py:56-79 (shortened)
self.lock = open(str(STORE) + ".lock", "w")
fcntl.flock(self.lock, fcntl.LOCK_EX)
...
fd, tmp = tempfile.mkstemp(dir=str(STORE.parent))
...
os.replace(tmp, STORE)
```

A missing or corrupt file gives a message that names the file and what to do.
Reading a corrupt file as "empty" and then writing over it is data loss with no
message. A hard-coded path into another repo is overridable too, and a missing
file is a plain error (row 38).

Why: scheduled jobs and the owner write the same files, and one bad write loses a
week of reminders.

Check: rows 37 to 41.

## 8. Errors in plain words

The user never sees a traceback, an interpreter message (`can't open file`) or a
raw shell error (`/dev/tty: Device not configured`). Every error says what failed
and what to try next, in the family shape:

```bash
# tools/zterminal-inbox.py:112 (the shape) and lib/z.sh:63 (z_usage)
sys.exit("zterminal inbox: no message %s  try: zterminal inbox list --all" % ref)
```

A failing step fails the command: `set -o pipefail`, no blanket `|| true`, and an
`exit` that carries the real status. Every call that leaves the process (the
network, `osascript`, another program) has a deadline, and a timeout is a
sentence, not a hang (`subprocess.run(..., timeout=20)` in `zterminal-look.py:114`;
the Mac page's "Errors" row). Break each dependency on purpose and read what comes
out (a helper file renamed, a state file truncated, no terminal).

Why: the person reading the error cannot see the code, and an agent reading it
cannot tell a typo from a bug.

Check: rows 42 to 44 and 64.

## 9. Resource mindfulness

`-V`, `-h`, `help` and `examples` finish in under 100 ms and start no
interpreter. No Python, no `ps` loop, no network call at shell start or at tool
start unless the verb is about that. A screen opens with a bounded number of
helper launches: count them, and compute a list once and reuse it. Temp files
are removed on every exit path with a `trap`. Background work is niced, bounded
and stopped with the tool. A scan that can pass a second shows the shared progress line and keeps
its last result for five minutes (`tui/scan.sh`, or `scan.py` from Python). A tool never leaves a daemon, cron job or LaunchAgent
behind without the owner asking (`rules/unprompted-infra-scope-creep.md`).

Check with `time TOOL -V` and by reading how many times the screen function runs
the helper before the first frame (rows 45 to 47).

Why: the owner opens a new terminal tab dozens of times a day, and a tool that
adds 300 ms to each is paid for all day.

## 10. Docs

The manifest row has a sentence description, not a path. `tools/README.md` has a
row. `zcmd add` writes the tldr page; `tldr TOOL` shows it. The first sentence of
the file header says what the tool is for in human terms, mechanism after. Help
is plain: short sentences, the verb the person types first, and none of the tells
in the Mac page's "Words on screen" section (status codes, enum names or paths
where a sentence belongs, a problem with no fix beside it, buttons or verbs that
do not say what happens). A verb tool with more than five verbs has a zsh
completion in `zcmd/completions/` (`_zcmd`, `_download` and `_zrecover` are the
existing ones). For the voice, read `rules/audience-aware-writing.md` and
`conventions/doc-writing.md` first.

Check: rows 48 to 51.

## 11. Install, registration and setup

`zcmd add NAME` writes the tool, its test, the manifest row, the README row and
the tldr page, and links it onto PATH. After that `zcmd doctor` reports nothing
for it and `zcmd which NAME` is the repo file. A tool that finds helper files
beside itself follows the link first, because the owner starts it through a
link in `~/.local/bin` (handbook trap A10). `real_dir` in `tools/zterminal:23-32`
is the loop to copy.

Help works on a fresh clone with no `~/.claude` (`standard.test.sh:128-131`),
and `examples` without the library says why and exits 1 instead of printing
nothing.

Setting up the codebase: a clone gets running with `zcmd install` (links tools
and completions onto PATH), then `bash tests/all.sh`. The README says so, and
names what the tests need (`tmux` for `smoke.sh`, `fzf`, `shellcheck`, a
`python3`). This is the CLI counterpart of the Mac repo's `AGENTS.md` setup
guide. A tool kept in its own repo carries the same two commands in its README.

Check: rows 52 to 54 and 65.

## 12. Testing

Cover the key paths and the edge cases. Do not write a test per getter.

Key paths are the verbs a person types daily. Edge cases are the empty list, a
missing file, a corrupt file, a bad flag, no terminal, a second writer, and the
second spelling of an id. Tests point every store at a temp folder with the env
overrides from section 7 and leave the owner's real files alone. The reference
is `tests/ztrash.test.sh:15-19`: a scratch folder, a trap that trashes it, and
`ZTRASH_DIR` aimed at it before anything runs.

Three rules make the suite worth running:

1. Enter by the owner's door. Call the tool by its dispatcher and installed
   name, so the tool's own re-exec of itself (`--__rows`, `--__act`) is covered.
   A test that calls the helper alone is green while the screen is dead.
2. Every guard has a test that goes red when the guard is removed. Break the
   thing it protects, watch the test fail, restore it (`rules/exercise-based-verification.md`).
   That includes the unknown-flag guard and its exemption for hidden verbs.
3. The suite is wired in: `tests/all.sh` runs it, and the tool's first read-only
   verb is in the `w=(...)` case of `standard.test.sh:113-118`.

Why: a suite that does not cover the way the owner starts the tool measures a
different program.

Check: rows 55 to 59.

## 13. Release and changelog

A tool that lives and ships only inside `its-my-config` needs none of this: the
commit history is the changelog and `zcmd install` is the install. A tool that
ships outside the repo (its own GitHub repo, a download) needs a README with the
install steps and one example, a `CHANGELOG.md` with an `Unreleased` section and
one dated section per release, a git tag equal to `tool -V`, and release notes
that say what the owner can now do. Public or private follows
`rules/git.md` (private in the versable-git org).

Check: row 60.

## 14. Code practices

- **bash 3.2.** `#!/usr/bin/env bash` resolves to macOS bash 3.2 here. No
  `declare -A`, `mapfile`, `readarray`, `${v,,}` or `read -i` (handbook A2, the
  traps that actually bit). Plain `sh` is fine where nothing needs more.
- **shellcheck.** Shell tools pass `shellcheck -S warning`, or each finding left is
  explained in a comment.
- **Python.** Helpers start with `#!/usr/bin/python3` and use the standard library
  only. A tool that needs a package runs it through `uv run --with PKG`, exposes
  an override variable for the interpreter, and never asks for a global
  `pip install` (`cli-help-design.md`, the `uv` section; `zconvert` is the reference).
- Name a library function once. A helper written into each tool drifts (trap A18);
  if it draws part of a screen it belongs in `tuikit.py`.

Check: rows 66 to 68.

## Running an audit

1. Read the tool's files and its tests. List them in the report.
2. Run the checklist top to bottom. For each row write pass, fail or n.a., with
   the command output line or `file:line` that shows it.
3. Run only read-only and test-isolated commands, one command per call. Never run a
   verb that changes the owner's real state (a pinned panel, a saved look, an inbox
   row, the live Ghostty look). Make `/tmp/cli-audit/` and aim every store at it
   with the tool's env overrides (row 38). A hidden `--__` verb is safe to run only
   when it reads (`--__rows`, `--__header`, `--__detail`, `--__feed`). Never run an
   action callback (`--__act`, `--__try`, `--__undo`, `--__flow save`, `--__edit`)
   against live state. A store with no override cannot be audited safely: write
   `UNCONFIRMED: <reason>` for the rows that need it.
4. End with a ranked list of the failures worth fixing, each with the concrete
   fix. A failure that stops the tool opening ranks above anything cosmetic.
5. Keep a Status column in the report (open, fixed in a commit, re-checked), so a
   later reader does not re-report closed rows, and give line numbers with the
   commit they were read at. Line citations rot as the tool changes.
6. Save the report as `~/.claude/assets/reports/YYYYMMDD-cli-tui-audit/TOOL.md` and link it here if it taught something new.

The worked example is `~/.claude/assets/reports/20261203-cli-tui-audit/zterminal.md`
and it is the one to copy, Status column included.

## Audit checklist

The last column says whether a machine already checks the row today. "yes (X)"
means running X fails when the row fails. "partly" says in the row what is
missing. "no" means a person or an agent reads and runs the command.

Every runnable command is in "Commands by row" below the table, not in the table,
so it can be copied from this file as written. In it, `TOOL` is the installed
name, `VERB` and `SCREEN` are words the tool takes, and commands run from the
zcmd folder (`~/Code/Claude/its-my-config/shell/zcmd`). `tools/TOOL*` means the
tool and its helpers (test files match too; read the hits). `<SCRATCH>` stands for
the tool's env overrides pointed at `/tmp/cli-audit/`, as `NAME=/tmp/cli-audit/x`
pairs after `env`. Read the exit status the shell reports for the command (the
Bash tool prints a non-zero one; in a terminal, run `echo $?` as the next command).
No output from an `rg` check means no match.

| # | Check | What to read or expect | Machine-checked? |
|---|---|---|---|
| 1 | `-h`, `--help` and `help` print the same text and exit 0 | three exit statuses of 0, two empty diffs | yes (standard.test.sh) |
| 2 | Help starts with `name: purpose` | the first line | yes (standard.test.sh) |
| 3 | Help fits 40 lines | the count is 40 or less | yes (standard.test.sh) |
| 4 | Every description starts in one straight column | in help and in `examples`, no row runs into its description | no |
| 5 | `TOOL examples` works (4 to 50 lines), help names it, every flag in it is handled | exit 0, the family test passes | yes (standard.test.sh) |
| 6 | `-V` prints `name X.Y.Z`, and the version is written once | one hit for the version, not two | partly: format only |
| 7 | Every verb answers `-h` or `help VERB` with exit 0 | one run per verb | no |
| 8 | Aliases and flags a verb takes are named in help | compare the `case` arms in the tool with help | no |
| 9 | Name follows the table and clashes with no command on PATH | `command -v` before install prints nothing | partly: `zcmd add` refuses clashes |
| 10 | Hidden verbs are `--__name` and absent from help at every level | no `--__` in any help, and no typeable callback verbs listed in a verb's help | no |
| 11 | Reserved flags keep their family meaning | exit 0 | yes (standard.test.sh) |
| 12 | Unknown flag exits 2, before and after the first verb | exit 2 both times | yes (one verb per tool) |
| 13 | Unknown flag exits 2 after every verb, including verbs handed to a helper, and for single-dash words | repeat row 12 for each verb and with `-x` | no |
| 14 | Every `--__verb` the tool runs on itself is accepted by its own dispatcher | exit 0 for each read-only one, against scratch state only (see Running an audit, step 3) | no |
| 15 | A dash word is never stored or used as data | the verb refuses it, on a scratch store | no |
| 16 | Data on stdout, notes and errors on stderr | the first shows data only, the second shows the notes | no |
| 17 | Piped output has no escape codes, except the fzf feed and preview verbs, which keep them | a plain verb prints no count, a feed verb prints one | partly: help only |
| 18 | `NO_COLOR=1` and `TERM=dumb` turn colour off, and the gate checks both fds | no count under either, and the hits name stdout and stderr | no |
| 19 | A listing meant for pipes offers `--json`, never coloured | no escapes in the JSON | no |
| 20 | Exit codes are 0 success, 1 failure, 2 typed wrong, in helpers too | run one of each, read the status | partly: 2 for unknown flag |
| 21 | Section titles are bold white in a terminal | a count above 0 | yes (standard.test.sh) |
| 22 | Own colours, in shell or Python, carry `z-handroll: why` in every file | exit 0 | partly: standard.test.sh reads the main file only |
| 23 | Built from the tui library and `lint.py` prints 0 findings | `0 findings` | yes (lint.py) |
| 24 | `smoke.sh` passes for every screen, started by the installed name | `PASS` | yes (smoke.sh) |
| 25 | `smoke.sh --keys` passes for every screen a key opens | `PASS`, with scratch stores | yes (smoke.sh) |
| 26 | A broken helper gives a plain error, never an empty frame | a sentence naming the helper | no |
| 27 | Every key in the legend is bound, and every bound key is in the legend | read both lists, a test asserts both ways | partly: a test exists for look only |
| 28 | Empty and error states show a message row | open the screen on an empty scratch store | no |
| 29 | With no terminal the screen falls back to plain text and nothing waits | returns before 20 s with exit 0 (124 means it hung) | no |
| 30 | Header and rows are under 55 characters, nothing cut with `··` | read both prints | no |
| 31 | A destructive verb confirms through `tui_confirm`; Enter means No, no terminal means no, and `-y` is what lets it run headless | nothing deleted | no |
| 32 | A dangerous verb refuses without `-y`, even at a terminal | read the verb, try it on a scratch store | no |
| 33 | `--dry-run` shows every step and changes nothing, and a test proves it | the files are unchanged afterwards | no |
| 34 | Removal uses `trash` (a tool's own temp files may use `rm`); tools that call `ps` or `lsof` front-load PATH | read each hit | no |
| 35 | Stored text is never run unseen | each hit is text the person typed, or is shown and confirmed first | no |
| 36 | A change to a file the owner keeps is one added line, after a backup, on a yes | read the connect step and its test | no |
| 37 | State lives under `~/.local/state/zcmd/` (own subfolder only for several files), never in the repo | every hit is a declared exception | no |
| 38 | Every path read or written has an env override named as in section 2 | each path in the hits has a variable | no |
| 39 | Files are replaced whole: temp file in the same folder, then rename | every write to a store is in the first list, `write_text` is on a throwaway file | no |
| 40 | A read-modify-write shared with another writer holds a lock | a hit for each such store | no |
| 41 | A missing or corrupt state file gives a message that names the file, on a read verb and on a write verb | both refuse, and the render or store is unchanged | no |
| 42 | No traceback, interpreter error or raw shell error reaches the user | rename each helper and dependency in turn, read stderr | no |
| 43 | Each error says what failed and what to try next | read the stderr from rows 41 and 42 | no |
| 44 | A failing step fails the command | `pipefail` is set, the fixed-string search for the blanket true fallback finds none, the status of a failing helper comes through | no |
| 45 | `-V`, `-h`, `help` and `examples` take under 100 ms and start no interpreter | the real time | no |
| 46 | A screen opens with a bounded number of helper launches | count the helper calls before the first frame | no |
| 47 | Temp files are removed on every exit path; background work is niced and stopped with the tool | a `trap` for each `mktemp` | no |
| 48 | The manifest row has a sentence description | one row | yes (standard.test.sh) |
| 49 | `tools/README.md` has a row and `tldr TOOL` works | both print something | no |
| 50 | Help and the file header are plain: the first sentence says what it is for, none of the tells in section 10 | read both | no |
| 51 | A verb tool with more than five verbs has a zsh completion | the file exists | no |
| 52 | `zcmd doctor` reports nothing for the tool and `zcmd which TOOL` is the repo file | read both | partly: doctor is a command, not a suite |
| 53 | Helper files beside the script are found when started through a link | run by name from another folder, and a test that starts it through a link | no |
| 54 | Help works with no `~/.claude`; `examples` says why when the library is missing | help prints, examples exits 1 with a reason | yes (standard.test.sh) |
| 55 | A test file exists, `tests/all.sh` runs it, and the first read-only verb is in `standard.test.sh` | a hit in each file | no |
| 56 | Tests point every store at a temp folder; the real stores are untouched after a run | the modified time is the same before and after | no |
| 57 | Key paths and edge cases covered (empty, missing, corrupt, no terminal, bad flag, second writer), without per-getter tests | list the test names, match them to sections 3 to 8 | no |
| 58 | Tests enter by the owner's door: installed name and dispatcher, not the helper alone | read how the test builds its command, run the screen's read-only hidden verbs through the dispatcher | no |
| 59 | Each guard has a test that goes red when the guard is removed | copy the tool to a scratch folder, remove the guard, run the suite, restore | no |
| 60 | A tool shipped outside the repo has README, install steps, tag equal to `-V`, `CHANGELOG.md`, release notes | the tag and an `Unreleased` section | no (n.a. for in-repo tools) |
| 61 | Every screen leaves on `q`, `esc` and Ctrl-C, and `?` shows the keys; lowercase safe, UPPER or ctrl destroys | each of the three ends the screen (the print says "ended with status 0"; smoke then reports blank, which is expected), and the legend lists `?` | no |
| 62 | A screen with several views names the current one, and keeps the place when a row opens another screen and returns | a `start:pos` bind, and the cursor row after a step in and back | no |
| 63 | Every screen was read on a dark and on a light background, and no meaning rides on colour alone | two frames, or "colour not looked at" | no |
| 64 | Every call to the network or another program has a deadline and a sentence on timeout | each hit has a timeout (look for curl and wget in the tool by eye) | no |
| 65 | A fresh clone gets running from the README: `zcmd install`, then `bash tests/all.sh` | both commands are named | no |
| 66 | Shell tools use no bash 4 features | no hits | no |
| 67 | Shell tools are shellcheck clean at warning level, or each finding is explained | no findings | no |
| 68 | Python helpers use `#!/usr/bin/python3` and the standard library, or `uv run --with`, and never ask for a global `pip install` | read the first list, the second prints nothing | no |
| 69 | A picker whose Enter destroys matches exactly by default | `--exact` on that picker | no |
| 70 | A bulk destroy prints the count and ids before it asks, and any "all" sentinel has a floor check | read the verb | no |
| 71 | Output meant for saving is source by default, and the pretty form needs `--render` | no box-drawing in the saved file | no |
| 72 | Structured output goes through one printer (`z_row` and `z_title` in shell, `Printer` in Python) | each file uses it for its rows | no |
| 73 | A listing a person might pipe offers `--json`, and `--plain` for the same rows with no colour or boxes (`cli-help-design.md` pipe mode) | both exit 0 and print the same items | yes |
| 74 | Help runs USAGE, then EXAMPLES (3 to 7, notes in a straight column), then the commands (`STANDARD.md` Help) | read the order and count the examples | no |
| 75 | A refusal under `--json` is JSON, for every verb and for an unknown verb | `TOOL nope --json` prints an object with `ok: false`, not a sentence | no |
| 76 | Acting on one item leaves its neighbours alone, where items share files, a lock or a server | make two, stop or delete one, look at both | no |
| 77 | "Could not read it" is told apart from "there is none" | make the source fail, read the row: it never says none, zero or empty | no |
| 78 | A background service answers status and stop while it is doing its work | start a slow job, ask for status, expect the same pid | no |
| 79 | A scan shows a sign of life within a second and is never silent for over two while it works. Its last result is shown at once for five minutes, with its age, and a delete never relies on it | `alive:` with both times, `PASS`; run twice, the second shows the age; `scan.sh` or `scan.py` in the tool | partly: smoke.sh `--alive` times it, the age is read |

Rows 61 to 74 were added after the first audit, 75 to 78 after the lm audit of 2026-12-14, 79 with the shared scan parts.
The family test checks rows 1 to 3, 5, 6 (format only), 11, 12 (one verb), 17
(help only), 21, 22 (main file only), 48 and 54. Everything else on the table is
what a green `standard.test.sh` does not tell you.

### Commands by row

Rows that are only reading have no commands. Write `<SCRATCH>` out in full before
running anything that can write.

```bash
# 1
TOOL -h > /tmp/cli-audit/h1.txt
TOOL --help > /tmp/cli-audit/h2.txt
TOOL help > /tmp/cli-audit/h3.txt
diff /tmp/cli-audit/h1.txt /tmp/cli-audit/h2.txt
diff /tmp/cli-audit/h1.txt /tmp/cli-audit/h3.txt
# 2
sed -n 1p /tmp/cli-audit/h1.txt
# 3
wc -l /tmp/cli-audit/h1.txt
# 4
TOOL examples
# 5
bash tests/standard.test.sh
# 6
TOOL -V
rg -n '[0-9]+\.[0-9]+\.[0-9]+' tools/TOOL
# 7
TOOL VERB -h
# 9
command -v NAME
zcmd which NAME
# 10
rg -n -e '--__' /tmp/cli-audit/h1.txt
TOOL VERB -h > /tmp/cli-audit/vh.txt
rg -n -e '--__' /tmp/cli-audit/vh.txt
# 11
python3 tests/standard_check.py reserved TOOL /tmp/cli-audit/h1.txt
# 12
TOOL --zz-not-a-flag
TOOL VERB --zz-not-a-flag
# 13: a stray flag in place of the operand, and next to a valid one (scratch state, a real id)
TOOL VERB -x
env <SCRATCH> TOOL VERB REAL-ID -x
env <SCRATCH> TOOL VERB -h --zz-not-a-flag
# 14, step 1: the hidden verbs the tool runs on itself
rg -o -e '--__[a-z-]+' tools/TOOL
# 14, step 2: only a read-only one, against scratch state (zterminal shown)
env ZTERMINAL_INBOX_FILE=/tmp/cli-audit/inbox.json ZTERMINAL_INBOX_RENDER=/tmp/cli-audit/inbox.txt ZTERMINAL_LOOK_DIR=/tmp/cli-audit/look ZTERMINAL_GHOSTTY_CONFIG=/tmp/cli-audit/ghostty.conf zterminal look --__rows
# 15 (VERB is a verb that stores its words, zterminal: inbox add)
env <SCRATCH> TOOL VERB x -y
# 16
TOOL VERB 2>/dev/null
TOOL VERB >/dev/null
# 17
TOOL VERB > /tmp/cli-audit/o.txt
rg -c '\x1b\[' /tmp/cli-audit/o.txt
# 17, the exception: a feed verb piped must still print a count
env <SCRATCH> TOOL VERB --__rows > /tmp/cli-audit/feed.txt
rg -c '\x1b\[' /tmp/cli-audit/feed.txt
# 18: run on a terminal (script gives one), so a pipe is not what turns colour off
script -q /tmp/cli-audit/c1.txt env NO_COLOR=1 TOOL VERB
script -q /tmp/cli-audit/c2.txt env TERM=dumb TOOL VERB
script -q /tmp/cli-audit/c3.txt bash -c 'TOOL VERB 2>/tmp/cli-audit/err.txt'
rg -c '\x1b\[' /tmp/cli-audit/c1.txt /tmp/cli-audit/c2.txt /tmp/cli-audit/c3.txt
rg -n 'isatty|-t 1|-t 2' tools/TOOL*
# 19
TOOL list --json
# 21
script -q /tmp/cli-audit/t.txt TOOL -h
rg -c '\x1b\[1;37m' /tmp/cli-audit/t.txt
# 22
python3 tests/standard_check.py handroll tools/TOOL tools/TOOL-HELPER.py
# 23
python3 ~/.claude/scripts/tui/lint.py tools/TOOL tools/TOOL-HELPER.py
# 24
bash ~/.claude/scripts/tui/smoke.sh -- TOOL SCREEN
# 25
env <SCRATCH> bash ~/.claude/scripts/tui/smoke.sh --keys "j" -- TOOL SCREEN
# 26
env ZTERMINAL_INBOX_PY=/nonexistent/x.py zterminal inbox list
# 28
env <SCRATCH> TOOL SCREEN --__rows
# 29
timeout 20 TOOL SCREEN </dev/null
# 30
bash ~/.claude/scripts/tui/smoke.sh --size 150x44 -- TOOL SCREEN
bash ~/.claude/scripts/tui/smoke.sh --size 100x30 -- TOOL SCREEN
# 31
env <SCRATCH> TOOL VERB </dev/null
# 33
env <SCRATCH> TOOL VERB --dry-run
# 34
rg -n '\brm\b|PATH=' tools/TOOL*
# 35
rg -n 'eval |sh -c|bash -c' tools/TOOL*
# 37
rg -n '\.config|\.cache|\.local/state' tools/TOOL*
# 38
rg -n 'environ|:-\$HOME|"\$HOME/' tools/TOOL*
# 39
rg -n 'mkstemp|os.replace|mv ' tools/TOOL*
rg -n 'write_text' tools/TOOL*
# 40
rg -n 'flock|lockf' tools/TOOL*
# 41, step 1: make the folder, seed a banner to compare against, then a cut-off store
mkdir -p /tmp/cli-audit/corrupt
printf 'banner before\n' > /tmp/cli-audit/corrupt/inbox.txt
printf '{"items": [' > /tmp/cli-audit/corrupt/inbox.json
# 41, step 2: a read verb, then the render verb, then a write verb; after each, the store and
# the banner must be byte-for-byte as before (cmp them against copies)
env ZTERMINAL_INBOX_FILE=/tmp/cli-audit/corrupt/inbox.json ZTERMINAL_INBOX_RENDER=/tmp/cli-audit/corrupt/inbox.txt zterminal inbox list
env ZTERMINAL_INBOX_FILE=/tmp/cli-audit/corrupt/inbox.json ZTERMINAL_INBOX_RENDER=/tmp/cli-audit/corrupt/inbox.txt zterminal inbox render
env ZTERMINAL_INBOX_FILE=/tmp/cli-audit/corrupt/inbox.json ZTERMINAL_INBOX_RENDER=/tmp/cli-audit/corrupt/inbox.txt zterminal inbox add "x scratch"
# 41, step 3: repeat step 2 with valid JSON but a record missing a field readers need
printf '{"items":[{"id":"m0001"}]}' > /tmp/cli-audit/corrupt/inbox.json
# 42 (zterminal shown)
env ZTERMINAL_INBOX_PY=/nonexistent/x.py zterminal inbox list
# 44
rg -n 'pipefail' tools/TOOL*
rg -n -F '|| true' tools/TOOL*
# 45
time TOOL -V
# 47
rg -n 'mktemp|trap|nice' tools/TOOL*
# 48
rg -n '^TOOL' manifest.tsv
# 49
rg -n TOOL tools/README.md
tldr TOOL
# 51
ls completions/_TOOL
# 52
zcmd doctor
zcmd which TOOL
# 54
env HOME=/tmp/cli-audit/empty TOOL -h
env ZCMD_LIB=/nonexistent TOOL examples
# 55
rg -n TOOL tests/all.sh tests/standard.test.sh
# 56
stat -f '%Sm' REAL_STORE
# 60
git tag
rg -n Unreleased CHANGELOG.md
# 61 (one run per key, on a scratch store)
env <SCRATCH> bash ~/.claude/scripts/tui/smoke.sh --keys "q" --may-exit -- TOOL SCREEN
env <SCRATCH> bash ~/.claude/scripts/tui/smoke.sh --keys "Escape" --may-exit -- TOOL SCREEN
env <SCRATCH> bash ~/.claude/scripts/tui/smoke.sh --keys "C-c" --may-exit -- TOOL SCREEN
rg -n -F -e '"?:' tools/TOOL
# 62
rg -n 'start:pos' tools/TOOL
# 64
rg -n 'https?://|urlopen|timeout' tools/TOOL*
# 65
rg -n -e 'zcmd install' -e 'all.sh' README.md
# 66
rg -n -e 'declare -A' -e 'mapfile' -e 'readarray' -e 'read -i' tools/TOOL
rg -n '\$\{[A-Za-z_]+(,,|\^\^)' tools/TOOL
# 67
shellcheck -S warning tools/TOOL
# 68
rg -n '^#!' tools/TOOL*
rg -n 'pip install' tools/TOOL*
# 69
rg -n -e '--exact' tools/TOOL
# 71
TOOL VERB > /tmp/cli-audit/o.txt
rg -c '[│╭╮╰╯]' /tmp/cli-audit/o.txt
# 72
rg -n -e 'Printer' -e 'z_row' -e 'z_title' tools/TOOL*
# 73
env <SCRATCH> TOOL list --json
env <SCRATCH> TOOL list --plain
# 74
TOOL -h
# 79: a command that ends takes --may-exit, a screen takes --until with a word of its first list
bash ~/.claude/scripts/tui/smoke.sh --alive --may-exit -- TOOL VERB
rg -n 'scan\.sh|tui_progress|import scan' tools/TOOL*
```

Row 59 has no one-line command: copy the tool and its tests to a scratch folder,
remove the guard there, run the suite and read the red line, then delete the copy.

## Where to go next

- Building a new tool: `zcmd add NAME --shape flag|verbs|tui|wrap`, then this
  checklist before calling it done.
- A new screen: `bash ~/.claude/scripts/tui/new-screen.sh NAME`, handbook sections
  5 and 11.
- Open work on the family test: the gaps above (rows 13, 14, 17, 22, 55, 58) are
  candidates for new checks in `standard.test.sh`.

### Known gaps in the references

Closed 2026-12-03: `vg` is registered in `manifest.tsv` as an outside tool (the real
one is `~/Code/Versable/vg/vg`; the template copy in zcmd was removed), and
`tests/ztrash.test.sh` runs in `tests/all.sh`. Every tool in the manifest has an
audit report in `~/.claude/assets/reports/20261203-cli-tui-audit/`.

Still open:

- `standard.test.sh` has no after-verb check for `ztrash` and `gcc-hub` (its
  first-verb list skips them) and no no-`~/.claude` help check for tools that wrap
  code in `~/.claude` (`zreclaim`, `zrecover`, `gcc-hub`).
- `STANDARD.md` writes the env prefix as `Z<TOOL>_<THING>` and leaves `TERM=dumb`
  out of the colour gate. This page reads the first by its example and follows
  `z.sh` for the second.

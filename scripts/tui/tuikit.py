#!/usr/bin/python3
"""The parts a list-and-preview screen needs besides fzf itself, for tools written in Python.

Import it (`sys.path.insert(0, "~/.claude/scripts/tui")`, then `import tuikit`) or run it from a
shell script. Everything here writes ANSI unconditionally: it draws screens, and a screen is
always a terminal. Guide and worked examples: ~/.claude/conventions/tui-screen.md.

# tui_dialog TITLE --line TEXT... --key "y:save:green"...: a box over the live screen; prints the key pressed
# tui_legend --per-row N "enter:change:cyan"...: an aligned, colour-coded key legend for --footer
# tui_clicked --per-row N CELLS...: in fzf's click-footer, the action that presses the legend key under the pointer
# tui_title TEXT / tui_section TEXT: the two rules a preview pane is built from (Python: tuikit.title, tuikit.section)
# tui_look: the --color fzf needs to be readable on this terminal, dark or light (Python: tuikit.look)
# tui_layout COLS LINES ROWS: where the preview goes in a window this size (Python: tuikit.layout)
# tui_spark N N N... / tui_meter SHARE [WIDTH]: a graph in one line of text / a bar for a share of 1
# tui_picture FILE [WIDTH]: a small image drawn in text, two pixels to a character
# tuikit.Store(FOLDER): saved, draft and history for a screen where trying is not saving (Python only)

  tuikit.py dialog "Save this?" --line "font size: 15, was 13" --key "y:save:green" --key "n:keep trying:cyan"
  tuikit.py legend --per-row 3 "enter:change:cyan" "u:put back:amber" "s:save:green"
  tuikit.py title "font size"        tuikit.py section "what it changes"
  tuikit.py spark 3 5 9 4            tuikit.py meter 0.62 20
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

GREEN, AMBER, CYAN, RED, BLUE, MAGENTA = "\033[32m", "\033[33m", "\033[36m", "\033[31m", "\033[34m", "\033[35m"
DIM, BOLD, PLAIN = "\033[2m", "\033[1m", "\033[0m"
TONES = {"green": GREEN, "amber": AMBER, "cyan": CYAN, "red": RED, "blue": BLUE, "magenta": MAGENTA}
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# The width a preview pane is drawn to. A side pane beside a list is rarely narrower than this.
PANE = 58


def bare(text):
    """Text without its colour codes, for measuring."""
    return ANSI.sub("", text)


def cells(text):
    """How many columns the text takes on screen. An emoji or a Chinese character takes two."""
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in bare(text))


def clip(text, width):
    """The text cut to a number of columns, ending in a dot-dot-dot character when it was longer. Colour is kept."""
    if cells(text) <= width:
        return text
    out, used, at = [], 0, 0
    for m in list(ANSI.finditer(text)) + [None]:
        for c in text[at:m.start() if m else len(text)]:
            step = cells(c)
            if used + step > width - 1:
                return "".join(out) + "\u2026" + PLAIN
            out.append(c)
            used += step
        if m:
            out.append(m.group())
            at = m.end()
    return "".join(out)


def title(text, width=PANE):
    """A pane's first two lines: what is being looked at, and a rule under it."""
    return [BOLD + text + PLAIN, DIM + "─" * width + PLAIN]


def section(text, width=PANE):
    """A blank line, then a divider with the section's name set into it. The same width for every section."""
    return ["", DIM + "── " + PLAIN + text.upper() + " " + DIM + "─" * max(0, width - len(text) - 4) + PLAIN]


def legend(rows, key_width=5, words_width=11):
    """A key legend as aligned columns: the key in colour, what it does beside it.

    `rows` is a list of rows, each a list of (key, words, tone). By convention green marks the key
    that keeps something, amber the keys that drop or undo, cyan the rest. Three cells fit a 55-column list.
    """
    out = []
    for row in rows:
        cells = []
        for n, (key, words, tone) in enumerate(row):
            # The last cell is not padded: trailing blanks inside colour codes would make the line read as too wide.
            width = words_width if n < len(row) - 1 else 0
            cells.append("%s%s%-*s%s %s%-*s%s" % (BOLD, tone, key_width, key, PLAIN, DIM, width, words, PLAIN))
        out.append(" ".join(cells))
    return "\n".join(out)


def key_at(rows, line, column, key_width=5, words_width=11):
    """The key whose legend cell was clicked, or "". `rows` is what `legend` was given; line and column start at 1.

    fzf keeps the mouse, so a legend that answers a click is the one way a key hint can be pressed.
    """
    if not 1 <= line <= len(rows):
        return ""
    n = (column - 1) // (key_width + words_width + 2)
    return rows[line - 1][n][0] if 0 <= n < len(rows[line - 1]) else ""


def clicked(rows, key_width=5, words_width=11):
    """What fzf does for a click in its footer: press that key. Bind it as `click-footer:transform(...)`."""
    try:
        line, column = int(os.environ["FZF_CLICK_FOOTER_LINE"]), int(os.environ["FZF_CLICK_FOOTER_COLUMN"])
    except (KeyError, ValueError):
        return ""
    key = key_at(rows, line, column, key_width, words_width)
    return "trigger(%s)" % key if key else ""


def spark(values, width=0):
    """A graph in one line of text, scaled from nothing to the largest value. A missing reading is a gap."""
    values = list(values)[-width:] if width else list(values)
    top = max([v for v in values if v is not None] or [0])
    return "".join(" " if v is None else "▁▂▃▄▅▆▇█"[min(7, int(8 * max(v, 0) / top)) if top > 0 else 0] for v in values)


def meter(share, width=20, tone=CYAN):
    """A bar for a share of 1, exact to an eighth of a character. None is drawn as unknown, never as empty."""
    if share is None:
        return DIM + "·" * width + PLAIN
    eighths = round(min(max(share, 0), 1) * width * 8)
    full, part = divmod(eighths, 8)
    body = "█" * full + (" ▏▎▍▌▋▊▉"[part] if part else "")
    return tone + body + PLAIN + DIM + "·" * (width - len(body)) + PLAIN


def picture(path, width=24):
    """A small image as lines of text, two pixels to a character. Empty when it cannot be read, so draw nothing then."""
    folder = tempfile.mkdtemp(prefix="tuikit-")
    bmp = Path(folder) / "small.bmp"
    try:
        subprocess.run(["sips", "-s", "format", "bmp", "--resampleWidth", str(width), str(path), "--out", str(bmp)], capture_output=True, timeout=20)
        data = bmp.read_bytes()
        start, wide = int.from_bytes(data[10:14], "little"), int.from_bytes(data[18:22], "little")
        tall, step = int.from_bytes(data[22:26], "little", signed=True), int.from_bytes(data[28:30], "little") // 8
        stride = (wide * step + 3) // 4 * 4
        rows = [[tuple(data[start + y * stride + x * step + c] for c in (2, 1, 0)) for x in range(wide)] for y in range(abs(tall))]
        rows = rows if tall < 0 else rows[::-1]
        return ["".join("\033[38;2;%d;%d;%d;48;2;%d;%d;%dm▀" % (a + b) for a, b in zip(rows[y], rows[y + 1])) + PLAIN for y in range(0, len(rows) - 1, 2)]
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return []
    finally:
        bmp.unlink(missing_ok=True)
        os.rmdir(folder)


def background():
    """"dark", "light", or "" when the terminal does not say. Ask before fzf opens: inside it, fzf would eat the answer."""
    import select
    import termios
    import tty as ttymod
    try:
        tty = os.open("/dev/tty", os.O_RDWR)
    except OSError:
        return ""
    before = termios.tcgetattr(tty)
    said = b""
    try:
        ttymod.setcbreak(tty, termios.TCSANOW)
        os.write(tty, b"\033]11;?\033\\")
        until = time.time() + 0.25
        while time.time() < until and not said.endswith((b"\007", b"\033\\")):
            if select.select([tty], [], [], max(0, until - time.time()))[0]:
                said += os.read(tty, 64)
    finally:
        termios.tcsetattr(tty, termios.TCSANOW, before)
        os.close(tty)
    m = re.search(rb"rgb:([0-9a-fA-F]+)/([0-9a-fA-F]+)/([0-9a-fA-F]+)", said)
    if not m:
        return ""
    red, green, blue = (int(part, 16) / (16 ** len(part) - 1) for part in m.groups())
    return "light" if 0.299 * red + 0.587 * green + 0.114 * blue > 0.5 else "dark"


def look(ground=None):
    """fzf's --color for this terminal. fzf assumes a dark one, and on a light one its lit row is a
    black bar and its hints fade out. When the terminal does not say, the lit row is marked without a fill."""
    ground = background() if ground is None else ground
    lit = {"dark": "bg+:237,fg+:-1:bold", "light": "bg+:254,fg+:-1:bold"}.get(ground, "bg+:-1,fg+:-1:bold")
    return "--color=%s,%s,gutter:-1,header:-1,footer:-1,info:-1:dim,prompt:6,query:-1:regular,ghost:-1:dim,pointer:5,hl:3,hl+:3,border:8,label:-1" % (
        "light" if ground == "light" else "dark", lit)


def layout(cols, lines, rows, chrome=6):
    """fzf's --preview-window for a window this size.

    Beside the list when there is width for both. Under it otherwise, after the list has had its rows.
    Gone when fewer than six lines would be left for it, because a sliver of a pane helps nobody.
    """
    if cols >= 110:
        return "right,58%,border-left"
    left = lines - min(rows + chrome, max(lines * 6 // 10, chrome + 6))
    return "down,%d,border-top" % left if left >= 6 else "hidden"


def choice(*pairs):
    """The line of keys a dialog offers, coloured like the legend. Each pair is (key, words, tone)."""
    return "   ".join("%s%s%s%s %s" % (BOLD, tone, key, PLAIN, words) for key, words, tone in pairs)


def read_key(tty):
    """One key from the terminal, without waiting for enter.

    fzf hands the terminal back to line-at-a-time typing a moment after it starts a command with
    `transform` or `execute-silent`. A key pressed then would sit unread until enter. So the mode is
    checked while waiting and set back to one-key-at-a-time whenever it has been changed.
    """
    import select
    import termios
    import tty as ttymod
    outer = termios.tcgetattr(tty)
    try:
        ttymod.setcbreak(tty, termios.TCSANOW)
        while True:
            ready, _w, _x = select.select([tty], [], [], 0.05)
            if ready:
                return os.read(tty, 1).decode("utf-8", "replace")
            now = termios.tcgetattr(tty)
            if now[3] & termios.ICANON:
                # Remember what the screen set, so that is what it gets back.
                outer = now
                ttymod.setcbreak(tty, termios.TCSANOW)
    finally:
        termios.tcsetattr(tty, termios.TCSADRAIN, outer)


def dialog(heading, lines, choices):
    """Draw a box in the middle of the screen, over whatever is there, and wait for one key.

    The screen underneath is left as it is, so the caller has it redrawn afterwards (fzf: `clear-screen`).
    Returns the key pressed, or "" when there is no terminal to ask on, which a caller must treat as "no".
    """
    try:
        tty = os.open("/dev/tty", os.O_RDWR)
    except OSError:
        return ""
    try:
        cols, rows = os.get_terminal_size(tty)
        # A line longer than the window is cut, not spilled over the box's edge.
        body = [clip(line, cols - 8) for line in [""] + list(lines) + ["", choices]]
        inner = min(cols - 6, max([cells(heading) + 4] + [cells(line) for line in body]) + 2)
        top, left = max(1, (rows - len(body) - 2) // 2), max(1, (cols - inner - 2) // 2)
        out = []

        def put(row, text):
            out.append("\033[%d;%dH%s" % (top + row, left, text))

        put(0, AMBER + "╭─ " + PLAIN + BOLD + heading + PLAIN + AMBER + " " + "─" * max(0, inner - cells(heading) - 3) + "╮" + PLAIN)
        for n, line in enumerate(body):
            put(n + 1, AMBER + "│" + PLAIN + " " + line + " " * max(0, inner - cells(line) - 1) + AMBER + "│" + PLAIN)
        put(len(body) + 1, AMBER + "╰" + "─" * inner + "╯" + PLAIN)
        os.write(tty, "".join(out).encode())
        return read_key(tty)
    finally:
        os.close(tty)


def notice(heading, lines):
    """A box that only tells, and closes on any key."""
    dialog(heading, lines, choice(("any key", "back", CYAN)))


class Unreadable(Exception):
    """A kept file is there but cannot be read, so nothing may be written over it."""


class Store:
    """What a screen keeps when trying a value is not saving it: a saved file, a draft and a history.

    Only `save` changes the saved file. Every save is kept, so there is always a way back. A file that
    is cut off raises Unreadable, so it is never taken for an empty one and written over.
    """

    def __init__(self, folder):
        self.folder = Path(folder)

    def read(self, name, default=None):
        try:
            return json.loads((self.folder / name).read_text())
        except FileNotFoundError:
            return default
        except (OSError, ValueError):
            raise Unreadable("%s cannot be read. Fix it or move it aside, then try again." % (self.folder / name))

    def write(self, name, value):
        """Replace a file in one step, so a reader never finds half of one."""
        target = self.folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(target.parent))
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=2)
        os.replace(tmp, target)

    def saved(self):
        return self.read("saved.json", {})

    def draft(self):
        tried = self.read("draft.json")
        return self.saved() if tried is None else tried

    def try_out(self, values):
        self.write("draft.json", values)

    def discard(self):
        self.write("draft.json", self.saved())

    def save(self, note=""):
        """Make the draft the saved one. The state before the first save is kept too."""
        was, now = self.saved(), self.draft()
        if not self.history():
            self._keep(was, "before the first save")
        self.write("saved.json", now)
        self._keep(now, note)

    def _keep(self, values, note):
        self.write("history/%d.json" % time.time_ns(), {"at": time.time(), "note": note, "values": values})

    def history(self):
        """Every save as (id, entry), newest first. One cut-off entry does not hide the rest."""
        out = []
        for path in sorted((self.folder / "history").glob("*.json"), reverse=True):
            try:
                out.append((path.stem, self.read("history/" + path.name)))
            except Unreadable:
                continue
        return out


def _rows(rest):
    """The --per-row option and the cells after it, as the rows `legend` takes."""
    per_row = 3
    if rest[:1] == ["--per-row"]:
        per_row, rest = int(rest[1]), rest[2:]
    cells = _cells(rest)
    return [cells[i:i + per_row] for i in range(0, len(cells), per_row)]


def _cells(specs):
    """Turn "key:words:tone" strings from a command line into (key, words, tone)."""
    out = []
    for spec in specs:
        key, words, tone = (spec.split(":") + ["", "cyan"])[:3]
        out.append((key, words, TONES.get(tone, CYAN)))
    return out


def main(argv):
    word, rest = (argv[0] if argv else ""), argv[1:]
    if word == "title" and rest:
        print("\n".join(title(" ".join(rest))))
    elif word == "section" and rest:
        print("\n".join(section(" ".join(rest))))
    elif word == "legend":
        print(legend(_rows(rest)))
    elif word == "clicked":
        print(clicked(_rows(rest)))
    elif word == "look":
        print(look())
    elif word == "layout" and len(rest) == 3:
        print(layout(*map(int, rest)))
    elif word == "spark" and rest:
        print(spark([None if v == "-" else float(v) for v in rest]))
    elif word == "meter" and rest:
        print(meter(None if rest[0] == "-" else float(rest[0]), int(rest[1]) if len(rest) > 1 else 20))
    elif word == "picture" and rest:
        lines = picture(rest[0], int(rest[1]) if len(rest) > 1 else 24)
        print("\n".join(lines))
        return 0 if lines else 1
    elif word == "dialog" and rest:
        heading, lines, keys, rest = rest[0], [], [], rest[1:]
        while rest:
            flag, value, rest = rest[0], rest[1] if len(rest) > 1 else "", rest[2:]
            (lines if flag == "--line" else keys).append(value)
        print(dialog(heading, lines, choice(*_cells(keys))))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

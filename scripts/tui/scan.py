#!/usr/bin/python3
"""What a slow scan shows while it runs, and the last result it can show at once next time.

Two parts, for any tool that looks through a lot of files:

    Progress   the live line: what is being done, how far along, for how long
    LastScan   the last result, kept for five minutes and shown with its age

A Python tool imports this file. A shell tool sources scan.sh, which calls the words in main().
Progress goes to stderr, so a pipe gets data only.

# tui_scan (import scan): Progress and Bar for a live line, LastScan for a result kept five minutes
"""
import difflib
import hashlib
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

STORE = Path(os.environ.get("TUI_SCAN_DIR") or Path.home() / ".local/state/zcmd/scans")
KEEP_SECONDS = 300
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_ANSI = re.compile(r"\033\[[0-9;]*m")
_LOOKS = {"command": "36", "good": "32", "wait": "33", "note": "2"}


def ago(seconds):
    """An age in words: just now, 40s ago, 2 min ago."""
    if seconds < 5:
        return "just now"
    return f"{seconds:.0f}s ago" if seconds < 60 else f"{seconds // 60:.0f} min ago"


def live(stream=sys.stderr):
    """Whether a line on this stream can be drawn over."""
    return stream.isatty() and os.environ.get("TERM", "dumb") != "dumb"


def look(role, text):
    """Text in the colour of its role. For stderr at a terminal, where the live line goes."""
    plain = os.environ.get("NO_COLOR") or not live() or not text
    return text if plain else f"\033[{_LOOKS[role]}m{text}\033[0m"


class Progress:
    """The notes a tool writes on stderr as it works, and the one live line below them.

    Each phase leaves a line with its time. At a terminal a Bar redraws itself under them; anywhere
    else only the phase lines are printed. quiet silences it, verbose adds a line per finished item.
    """

    def __init__(self, quiet=False, verbose=False):
        self.quiet = quiet
        self.verbose = verbose and not quiet
        self.live = live() and not quiet
        self.start = time.time()
        self.lock = threading.RLock()
        self.bar = None

    def _write(self, text):
        sys.stderr.write(text)
        sys.stderr.flush()

    def line(self, text, force=False):
        """One note on its own line, above any live bar."""
        if self.quiet and not force:
            return
        with self.lock:
            self._write(("\r\033[K" if self.bar else "") + text + "\n")
            if self.bar:
                self.bar.draw()

    def out(self, text):
        """A result line on stdout that must not collide with the bar on stderr."""
        with self.lock:
            if self.bar:
                self._write("\r\033[K")
            print(text, flush=True)
            if self.bar:
                self.bar.draw()

    def phase(self, text):
        self.line(f"{look('command', '▸')} {text}")

    def finish(self, text, since):
        self.line(f"{look('good', '✓')} {text}  {look('note', f'{time.time() - since:.1f}s')}")

    def warn(self, text):
        self.line(f"{look('wait', '!')} {text}", force=True)

    def counter(self, label, total=0):
        return Bar(self, label, total)

    def done(self):
        self.line(look("note", f"done in {time.time() - self.start:.1f}s"))


class Bar:
    """The live line for one phase, ticked once per finished item. With no total it counts up."""

    def __init__(self, progress, label, total=0):
        self.p, self.label, self.total = progress, label, max(total, 0)
        self.n, self.note, self.since, self.frame = 0, "", time.time(), 0
        self.stop = threading.Event()

    def __enter__(self):
        if self.p.quiet:
            return self
        if not self.p.live:
            self.p.phase(self.label + (f" ({self.total})" if self.total else ""))
            return self
        with self.p.lock:
            self.p.bar = self
            self.draw()
        threading.Thread(target=self._spin, daemon=True).start()
        return self

    def _spin(self):
        while not self.stop.wait(0.1):
            with self.p.lock:
                self.frame += 1
                self.draw()

    def draw(self):
        if not self.p.live or self.p.bar is not self:
            return
        head = f"{look('command', SPINNER[self.frame % 10])} {self.label}  "
        if self.total:
            filled = min(24 * self.n // self.total, 24)
            head += f"{look('command', '█' * filled)}{look('note', '░' * (24 - filled))} {self.n}/{self.total}  "
        elif self.n:
            head += f"{self.n}  "
        room = shutil.get_terminal_size((100, 24)).columns - len(_ANSI.sub("", head)) - 1
        tail = f"{time.time() - self.since:.0f}s  {self.note}"
        self.p._write("\r\033[K" + head + look("note", tail[:max(room, 0)]))

    def tick(self, note=""):
        with self.p.lock:
            self.n += 1
            self.note = note
            self.draw()
        if self.p.verbose and note:
            self.p.line(f"  {look('note', f'{self.n}/{self.total}')} {note}")

    def __exit__(self, *exc):
        self.stop.set()
        with self.p.lock:
            if self.p.bar is self:
                self.p._write("\r\033[K")
                self.p.bar = None
        return False

    def finish(self, summary):
        self.p.finish(f"{self.label}: {summary}", self.since)


def _seal(text):
    """The first line of a kept result, which only the whole text fits."""
    return hashlib.sha1(text.encode(errors="replace")).hexdigest() + "\n"


class LastScan:
    """The last result of one tool for one question (its folders and options), for five minutes.

    It is for showing only. A tool about to delete something looks at its targets again, and
    drops every result of its own afterwards.
    """

    def __init__(self, tool, *question):
        self.tool = tool
        self.path = STORE / f"{tool}-{hashlib.sha1(chr(0).join(map(str, question)).encode()).hexdigest()[:16]}"

    def load(self):
        """The kept text and its age in seconds, or None when there is none whole and young enough."""
        try:
            age = time.time() - self.path.stat().st_mtime
            seal, _, text = self.path.read_text().partition("\n")
            whole = seal + "\n" == _seal(text)
            return (text, age) if whole and 0 <= age < KEEP_SECONDS else None
        except (OSError, UnicodeError):
            return None

    def save(self, text, since):
        """Keep a result whose scan began at since. One begun before the last delete is not kept."""
        try:
            STORE.mkdir(parents=True, exist_ok=True)
            marker = STORE / f"{self.tool}.dropped"
            if marker.exists() and marker.stat().st_mtime >= since:
                return
            for old in STORE.glob("*-*"):
                if time.time() - old.stat().st_mtime > KEEP_SECONDS:
                    old.unlink()
            part = self.path.with_suffix(f".{os.getpid()}")
            part.touch(mode=0o600)
            part.write_text(_seal(text) + text)
            os.replace(part, self.path)
        except OSError:
            pass    # with nothing kept, the next run scans again

    def drop(self):
        """Forget every result of this tool."""
        STORE.mkdir(parents=True, exist_ok=True)
        (STORE / f"{self.tool}.dropped").touch()
        for old in STORE.glob(f"{self.tool}-*"):
            old.unlink(missing_ok=True)


def changes(old, new, most=20):
    """What differs between two printed results, as lines that start with + or -."""
    lines = [f"{line[0]} {line[2:].strip()}" for line in difflib.ndiff(old.splitlines(), new.splitlines())
             if line[:2] in ("+ ", "- ") and line[2:].strip()]
    return lines[:most] + ([f"  {len(lines) - most} more"] if len(lines) > most else [])


def draw(path, label, owner):
    """Draw the live line for a shell tool from a file it writes (done TAB total TAB note), until it stops or dies."""
    bar = Bar(Progress(), label)
    bar.p.bar = bar
    while os.path.exists(path):
        try:
            os.kill(owner, 0)
            done, total, note = (Path(path).read_text().rstrip("\n").split("\t", 2) + ["", ""])[:3]
            bar.n, bar.total, bar.note = int(done or bar.n), int(total or bar.total), note or bar.note
        except ProcessLookupError:
            return
        except (OSError, ValueError):
            pass    # caught halfway through a write; the next look is a tenth of a second away
        bar.draw()
        bar.frame += 1
        time.sleep(0.1)


def main(argv):
    """The words scan.sh calls: draw, load, save, drop, changes."""
    word, rest = (argv or [""])[0], argv[1:]
    if word == "draw" and len(rest) == 3:
        try:
            draw(rest[0], rest[1], int(rest[2]))
        except KeyboardInterrupt:
            pass
    elif word == "load" and len(rest) > 2:
        kept = LastScan(rest[0], *rest[2:]).load()
        if not kept:
            return 1
        Path(rest[1]).write_text(kept[0])
        print(ago(kept[1]))
    elif word == "save" and len(rest) > 3:
        LastScan(rest[0], *rest[3:]).save(Path(rest[1]).read_text(errors="replace"), float(rest[2]))
    elif word == "drop" and len(rest) == 1:
        LastScan(rest[0]).drop()
    elif word == "changes" and len(rest) == 2:
        print("\n".join(changes(*(Path(p).read_text(errors="replace") for p in rest))))
    else:
        print(__doc__)
        return 0 if word in ("-h", "--help") else 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

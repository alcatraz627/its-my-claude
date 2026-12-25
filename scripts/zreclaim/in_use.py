#!/usr/bin/python3
"""Says whether a folder is in use, and by what, so a cleaner never deletes a program out from under its user.

A folder is in use when something installed, running or scheduled reaches into it:

- a command on PATH (a link, or a small launcher script) leads into it
- a running process has its program, an open or mapped file, its working folder or an argument there
- a LaunchAgent, the pm2 list, a hook in settings.json, an MCP server or a daily job names a path in it
- one of those programs sits beside it and runs on it: a script that calls .venv/bin/python, or a
  JavaScript program and its node_modules

    printf '%s\\n' FOLDER... | in_use.py [--tree PID]     prints FOLDER<TAB>why, for the ones in use

It exits 3 when it cannot tell, and a caller must then delete nothing. --tree leaves out the caller's
own process and everything it started. IN_USE_HOME reads another home folder, for tests.

The pm2 list and process arguments can hold secrets: only paths are taken from them, and a reason
names a program, a command or a file, never an argument.
"""
import ctypes
import ctypes.util
import json
import os
import plistlib
import re
import shlex
import struct
import sys
from pathlib import Path

HOME = Path(os.environ.get("IN_USE_HOME") or Path.home())
BIN_DIRS = ["~/.local/bin", "~/bin", "~/.cargo/bin", "/opt/homebrew/bin", "/usr/local/bin"]
PATHS = re.compile(r"""(?:~|\$HOME|\$\{HOME\})?/[^\s"'`;:|&<>()$,\\]+""")
SCRIPT_LIMIT = 512 * 1024


def _servers(config):
    """The MCP servers for every project, and those of one project."""
    return [one.get("mcpServers") for one in [config, *(config.get("projects") or {}).values()]]


# Lists of commands that may not be running now: the file, which part of it to read, and what to call it.
COMMAND_LISTS = [
    (".claude/settings.json", lambda config: [config.get("hooks"), config.get("statusLine")], "hook in settings.json"),
    (".claude.json", _servers, "MCP server"),
    (".claude/scripts/daily-run/jobs.json", lambda jobs: jobs, "daily job"),
]
JS = (".js", ".mjs", ".cjs", ".ts", ".tsx")


class CannotTell(Exception):
    """The evidence could not be read, so nothing may be called unused."""


class Processes:
    """What each running process has open, asked of the kernel (lsof takes minutes on this Mac)."""

    LISTFDS, BSDINFO, CWD, REGIONS, FD_PATH = 1, 3, 9, 22, 2

    def __init__(self):
        self.proc = ctypes.CDLL(ctypes.util.find_library("proc") or "libproc.dylib", use_errno=True)
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.buf = ctypes.create_string_buffer(1 << 20)

    def pids(self):
        ids = (ctypes.c_int * 16384)()
        return [p for p in ids[:max(self.proc.proc_listallpids(ids, ctypes.sizeof(ids)), 0)] if p > 0]

    def _info(self, pid, flavor, arg=0, size=None):
        got = self.proc.proc_pidinfo(pid, flavor, ctypes.c_uint64(arg), self.buf, size or len(self.buf))
        return self.buf.raw[:got] if got > 0 else b""

    def parent(self, pid):
        raw = self._info(pid, self.BSDINFO, size=136)
        return struct.unpack_from("I", raw, 16)[0] if len(raw) >= 20 else 0

    def program(self, pid):
        got = self.proc.proc_pidpath(pid, self.buf, 4096)
        return os.fsdecode(self.buf.raw[:got]) if got > 0 else ""

    def cwd(self, pid):
        raw = self._info(pid, self.CWD, size=2352)
        return _text(raw[152:1176])

    def files(self, pid):
        """Every file the process holds open, and every one mapped into it (a loaded library)."""
        table = self._info(pid, self.LISTFDS)
        for at in range(0, len(table) - 7, 8):
            fd, kind = struct.unpack_from("iI", table, at)
            if kind == 1:
                got = self.proc.proc_pidfdinfo(pid, fd, self.FD_PATH, self.buf, 1200)
                if got > 1024:
                    yield _text(self.buf.raw[got - 1024:got])
        address = 0
        while True:
            raw = self._info(pid, self.REGIONS, address, 1272)
            if len(raw) < 1272:
                return
            start, size = struct.unpack_from("QQ", raw, 80)
            yield _text(raw[-1024:])
            if start + size <= address:
                return
            address = start + size

    def arguments(self, pid):
        """The words the process was started with; the environment after them is never read out."""
        size = ctypes.c_size_t(len(self.buf))
        if self.libc.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, self.buf, ctypes.byref(size), None, 0):
            return []
        raw = self.buf.raw[:size.value]
        if len(raw) < 5:
            return []
        count = struct.unpack_from("i", raw)[0]
        words = raw[4:].split(b"\0", 1)[-1].lstrip(b"\0").split(b"\0")
        return [os.fsdecode(w) for w in words[:count]]


def _climb(table, folder, key, value):
    """Note key against a folder and every folder above it, stopping where it is already noted."""
    while len(folder) > 1:
        noted = table.setdefault(folder.lower(), {})
        if key in noted:
            return
        noted[key] = value
        folder = os.path.dirname(folder)


def _text(raw):
    return os.fsdecode(raw.split(b"\0")[0])


def _words(value):
    """Every text inside a plist or JSON value, leaving out environments, which hold secrets."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, inner in value.items():
            if key not in ("EnvironmentVariables", "env"):
                yield from _words(inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            yield from _words(inner)


class Evidence:
    """Everything that reaches into a folder right now. Read once, then ask why(folder) for as many as needed."""

    def __init__(self, tree=None):
        self.inside = {}     # folder -> reasons something in it is in use
        self.programs = {}   # folder -> the installed or running programs somewhere under it
        self._bins()
        self._agents()
        self._pm2()
        self._lists()
        self._running(tree)

    def why(self, folder):
        """The reasons this folder is in use, or an empty list."""
        folder = os.path.realpath(folder)
        reasons = list(self.inside.get(folder.lower(), {}))
        parent, name = os.path.split(folder)
        for program, reason in self.programs.get(parent.lower(), {}).items():
            if self._runs_on(program, parent, name):
                reasons.append(f"needed by {reason}")
        return list(dict.fromkeys(reasons))

    def _add(self, path, reason, program=True):
        """Note that something uses this path, under the name it was given and the place it leads to."""
        # The kernel already names a running program's files by where they really are.
        for spelled in {os.path.normpath(path), os.path.realpath(path)} if program else (path,):
            _climb(self.inside, spelled, reason, None)
            if program:
                _climb(self.programs, os.path.dirname(spelled), spelled, reason)

    def _add_text(self, text, reason):
        """Note every path written in a command line or a small script, a quoted one with spaces included."""
        found = PATHS.findall(text) + ([text] if text[:1] == "/" else [])
        if " " in text and len(text) < 4096:
            try:
                found += [word for word in shlex.split(text) if word[:1] in ("/", "~", "$")]
            except ValueError:
                pass    # an unbalanced quote; the plain search above still stands
        for path in dict.fromkeys(found):
            path = re.sub(r"^(~|\$HOME|\$\{HOME\})", lambda _: str(HOME), path)
            if path[:1] == "/" and len(path) < 1024 and "\n" not in path:
                self._add(path, reason)

    def _runs_on(self, program, parent, name):
        """Whether a program somewhere under parent needs parent/name beside it to run."""
        folder = os.path.dirname(program)
        while folder.lower() != parent.lower():
            if len(folder) <= 1 or os.path.exists(os.path.join(folder, ".git")):
                return False    # parent is outside the program's own project
            folder = os.path.dirname(folder)
        try:
            if not os.path.isfile(program) or os.path.getsize(program) > SCRIPT_LIMIT:
                return False
            text = Path(program).read_text(errors="replace")
        except OSError:
            return False
        first = text.split("\n", 1)[0]
        if name == "node_modules" and (program.endswith(JS) or re.match(r"#!.*\b(node|bun|deno)\b", first)):
            return True
        return "\0" not in text and re.search(r"[/\"'\s=]" + re.escape(name) + r"/[\w.@$]", text) is not None

    def _show(self, path):
        text = str(path)
        return "~" + text[len(str(HOME)):] if text.startswith(str(HOME) + "/") else text

    def _bins(self):
        for spelled in BIN_DIRS:
            folder = Path(str(HOME) + spelled[1:] if spelled[0] == "~" else spelled)
            try:
                entries = list(os.scandir(folder))
            except FileNotFoundError:
                continue
            except OSError as e:
                raise CannotTell(f"{folder}: {e.strerror}")
            for entry in entries:
                reason = f"command {self._show(entry.path)}"
                try:
                    hop = entry.path
                    for _ in range(16):     # each link on the way counts, not only where the last one ends
                        if not os.path.islink(hop):
                            break
                        hop = os.path.join(os.path.dirname(hop), os.readlink(hop))
                        self._add(hop, reason)
                    if hop == entry.path and entry.is_file() and entry.stat().st_size < 65536:
                        text = Path(hop).read_text(errors="replace")
                        if text.startswith("#!"):
                            self._add_text(text, reason)
                except OSError:
                    continue    # one unreadable command says nothing about the folder being judged

    def _agents(self):
        folder = HOME / "Library" / "LaunchAgents"
        for path in sorted(folder.glob("*.plist")) if folder.is_dir() else []:
            raw = self._read(path)
            try:
                words = list(_words(plistlib.loads(raw)))
            except Exception:  # noqa: BLE001 - a damaged plist is still searched for paths
                words = [raw.decode(errors="replace")]
            for word in words:
                self._add_text(word, f"LaunchAgent {path.stem}")

    def _pm2(self):
        path = HOME / ".pm2" / "dump.pm2"
        if not path.exists():
            return
        raw = self._read(path)
        try:
            for app in json.loads(raw):
                reason = f"pm2 {app.get('name')}"
                for key in ("pm_exec_path", "pm_cwd", "args", "exec_interpreter"):
                    for word in _words(app.get(key)):
                        self._add_text(word, reason)
        except (ValueError, AttributeError, TypeError):
            self._add_text(raw.decode(errors="replace"), "pm2 list")

    def _lists(self):
        for name, part, reason in COMMAND_LISTS:
            path = HOME / name
            if not path.exists():
                continue
            raw = self._read(path)
            try:
                words = list(_words(part(json.loads(raw))))
            except (ValueError, AttributeError, TypeError):
                words = [raw.decode(errors="replace")]
            for word in words:
                self._add_text(word, reason)

    def _read(self, path):
        try:
            return path.read_bytes()
        except OSError as e:
            raise CannotTell(f"{path}: {e.strerror}")

    def _running(self, tree):
        """Add what every process holds. The caller's own work, and the words its shells typed, are not use."""
        procs = Processes()
        pids = procs.pids()
        if os.getpid() not in pids or not procs.program(os.getpid()) or not procs.cwd(os.getpid()):
            raise CannotTell("running programs could not be read")
        parents = {pid: procs.parent(pid) for pid in pids}
        above = _line(tree or os.getpid(), parents)
        for pid in pids:
            line = _line(pid, parents)
            if os.getpid() in line or (tree and tree in line):
                continue
            program = procs.program(pid)
            cwd = procs.cwd(pid)
            reason = f"running {os.path.basename(program) or 'program'} ({pid})"
            for path in {program, cwd, *procs.files(pid)}:
                if path.startswith("/"):
                    self._add(path, reason, program=False)
            if pid in above:
                continue
            for word in procs.arguments(pid):
                if len(word) < 1024 and "/" in word and "\n" not in word:
                    self._add_text(word if word[0] in "/-" else os.path.join(cwd, word), reason)


def _line(pid, parents):
    """A process and everything above it."""
    line = []
    while pid and pid not in line:
        line.append(pid)
        pid = parents.get(pid, 0)
    return line


def main(argv):
    tree = None
    if len(argv) == 2 and argv[0] == "--tree" and argv[1].isdigit():
        tree = int(argv[1])
    elif argv:
        print(__doc__)
        return 0 if argv[0] in ("-h", "--help") else 2
    try:
        evidence = Evidence(tree)
    except CannotTell as e:
        print(f"in-use check: {e}", file=sys.stderr)
        return 3
    for folder in sys.stdin.read().split("\n"):
        reasons = evidence.why(folder) if folder else []
        if reasons:
            more = f", {len(reasons) - 3} more" if len(reasons) > 3 else ""
            print(f"{folder}\t{', '.join(reasons[:3])}{more}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

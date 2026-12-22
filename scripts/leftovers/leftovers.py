#!/usr/bin/env python3
"""Leftovers: big or temporary things an agent made, each with a date after which it may go.

The agent that makes something large or temporary (a working copy, a bundle, a backup) notes it here
with a generous date and the project it is for. Once the date passes, the next session to work in that
project is asked, once, to check it: today's session, or one that comes back in a month.
Nothing is ever deleted by this tool.

  leftovers.py add PATH --what "the docs bundles" [--for 90d] [--project DIR] [--agent NAME]
  leftovers.py list [--due]
  leftovers.py keep PATH [--for 90d]      still wanted: move the date
  leftovers.py done PATH                  gone, or no longer tracked

Guide: ~/.claude/features/leftovers.md. Tests: leftovers.test.py
Test overrides: LEFTOVERS_STORE, POL_NOW.
"""
import contextlib
import fcntl
import json
import os
import re
import sys
import time

HOME = os.path.expanduser("~")
STORE = os.environ.get("LEFTOVERS_STORE", os.path.join(HOME, ".claude", "state", "leftovers.json"))
DEFAULT_DAYS = 90
TOOL = "python3 ~/.claude/scripts/leftovers/leftovers.py"


class Refused(Exception):
    """A change that cannot be made, with the reason in plain words."""


def now():
    return float(os.environ.get("POL_NOW") or time.time())


def full(path):
    return os.path.realpath(os.path.expanduser(path))


def short(path):
    return "~" + path[len(HOME):] if path.startswith(HOME + "/") else path


def read():
    try:
        with open(STORE) as f:
            rows = json.load(f)["leftovers"]
        return [r for r in rows if isinstance(r, dict) and r.get("path") and r.get("until") and r.get("project")]
    except (OSError, ValueError, KeyError, TypeError):
        return []


@contextlib.contextmanager
def editing():
    """The rows, held for one change. Anything no longer on disk is dropped on the way."""
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    with open(STORE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = [r for r in read() if os.path.exists(r["path"])]
        yield rows
        tmp = STORE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"leftovers": rows}, f, indent=1, ensure_ascii=False)
        os.replace(tmp, STORE)


def parse(argv, flags):
    words, opts, i = [], {}, 0
    while i < len(argv):
        if argv[i].startswith("--"):
            if argv[i][2:] not in flags or i + 1 >= len(argv):
                raise Refused("unknown or unfinished option: %s" % argv[i])
            opts[argv[i][2:]] = argv[i + 1]
            i += 1
        else:
            words.append(argv[i])
        i += 1
    if len(words) != 1:
        raise Refused("give one path")
    return full(words[0]), opts


def date_from(text):
    m = re.match(r"^(\d{1,4})d$", text or "%dd" % DEFAULT_DAYS)
    if not m or int(m.group(1)) == 0:
        raise Refused("--for takes a number of days, such as 90d")
    return int(now()) + int(m.group(1)) * 86400


def add(argv):
    path, opts = parse(argv, ("what", "for", "project", "agent"))
    if not os.path.exists(path):
        raise Refused("there is nothing at %s" % path)
    if not opts.get("what"):
        raise Refused('say what it is: --what "the docs bundles"')
    row = {"path": path, "what": re.sub(r"\s+", " ", opts["what"]).strip()[:120], "until": date_from(opts.get("for")),
           "project": full(opts.get("project") or os.getcwd()), "agent": opts.get("agent") or "", "at": int(now())}
    if not os.path.isdir(row["project"]):
        raise Refused("there is no folder %s" % row["project"])
    with editing() as rows:
        rows[:] = [r for r in rows if r["path"] != path] + [row]
    return "%s may go after %s; %s will be asked" % (short(path), day(row["until"]), short(row["project"]))


def keep(argv):
    path, opts = parse(argv, ("for",))
    with editing() as rows:
        row = next((r for r in rows if r["path"] == path), None)
        if not row:
            raise Refused("%s is not on the list" % path)
        row["until"] = date_from(opts.get("for"))
    return "%s stays until %s" % (short(path), day(row["until"]))


def done(argv):
    path, _ = parse(argv, ())
    with editing() as rows:
        rows[:] = [r for r in rows if r["path"] != path]
    return "%s is off the list" % short(path)


def day(epoch):
    return time.strftime("%-d %b %Y", time.localtime(epoch))


def due(cwd):
    """(mark, words) for each thing past its date that belongs to the project `cwd` is in."""
    here = full(cwd) + "/"
    out = []
    for r in read():
        if now() < r["until"] or not here.startswith(r["project"] + "/") or not os.path.exists(r["path"]):
            continue
        p = short(r["path"])
        out.append(("%s@%d" % (r["path"], r["until"]),
                    "[leftover] %s (%s%s) passed its date on %s. Look inside before anything else. Still wanted: `%s keep %s`. "
                    "Not wanted: check nothing in it exists only there, move it to the Trash, then `%s done %s`, and tell the owner."
                    % (p, r["what"], ", made by " + r["agent"] if r.get("agent") else "", day(r["until"]), TOOL, p, TOOL, p)))
    return out


def main(argv):
    cmd, rest = (argv[0] if argv else "list"), argv[1:]
    if cmd == "list":
        rows = sorted((r for r in read() if "--due" not in rest or now() >= r["until"]), key=lambda r: r["until"])
        for r in rows:
            print("%-12s %-52s %-28s %s%s" % (day(r["until"]), short(r["path"]), short(r["project"]), r["what"], "" if os.path.exists(r["path"]) else "  (gone)"))
        if not rows:
            print("Nothing on the list.")
        return 0
    if cmd in ("add", "keep", "done"):
        try:
            print({"add": add, "keep": keep, "done": done}[cmd](rest))
            return 0
        except Refused as e:
            print("leftovers: %s" % e, file=sys.stderr)
            return 2
    print(__doc__.strip())
    return 0 if cmd in ("-h", "--help", "help") else 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

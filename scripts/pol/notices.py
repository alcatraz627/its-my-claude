#!/usr/bin/env python3
"""The owner's messages to every agent: written once, heard once by each session.

The owner writes one in Switchboard or their own terminal. A saved message reaches the sessions
running now and every one started later, until it ends or is removed. A one-off reaches only the
sessions running when it was sent. A session that has heard a message is not told again.

  notices.py list                       the messages, and how many sessions heard each
  notices.py json                       the same, for Switchboard
  notices.py add WORDS [--now] [--for 2d | --until EPOCH]
  notices.py remove ID
  notices.py hook-start | hook-prompt | hook-tool    what a session hears, and when

--now is the one-off; it ends after 2 days unless told otherwise. Only the owner writes: add and
remove refuse to run from an agent's shell.
Guide: ~/.claude/features/notices.md. Tests: notices.test.py. Mute: touch ~/.claude/.no-notices
Test overrides: POL_ROOT, NOTICES_STATE, LEFTOVERS_STORE, POL_NOW.
"""
import contextlib
import fcntl
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "leftovers"))
import leans  # noqa: E402
import leftovers  # noqa: E402
from leans import HOME, ROOT, Refused, now  # noqa: E402

STORE = os.path.join(ROOT, "notices.json")
STATE = os.environ.get("NOTICES_STATE", os.path.join(HOME, ".claude", ".notices-heard"))
MUTE = os.path.join(HOME, ".claude", ".no-notices")
MAX_WORDS, MAX_ROWS = 600, 20
ONE_OFF_S = 2 * 86400


def read():
    try:
        with open(STORE) as f:
            rows = json.load(f)["notices"]
        return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("words") and isinstance(r.get("at"), (int, float))]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def live(row):
    return not row.get("until") or now() < row["until"]


@contextlib.contextmanager
def editing():
    """The rows, held for one change. Messages that ended are dropped on the way."""
    leans.owner_only()
    os.makedirs(ROOT, exist_ok=True)
    with open(os.path.join(ROOT, ".notices.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = [r for r in read() if live(r)]
        yield rows
        tmp = STORE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"notices": rows}, f, indent=1, ensure_ascii=False)
        os.replace(tmp, STORE)


def add(argv):
    one_off = "--now" in argv
    words, opts = leans.parse([a for a in argv if a != "--now"], ("for", "until"))
    if len(words) != 1:
        raise Refused("usage: notices.py add WORDS [--now] [--for 2d | --until EPOCH]")
    text = leans.clean(words[0], MAX_WORDS, "The message", backslash="\\")
    if not text:
        raise Refused("write the message first")
    until = (leans.when_from(opts) or {}).get("until") or (int(now()) + ONE_OFF_S if one_off else None)
    row = {"id": "n%d" % int(now() * 1000), "words": text, "at": now()}
    if until:
        row["until"] = until
    if one_off:
        row["now"] = True
    with editing() as rows:
        if len(rows) >= MAX_ROWS:
            raise Refused("there are already %d messages; remove one first" % MAX_ROWS)
        rows.append(row)
    return row["id"]


def remove(argv):
    if len(argv) != 1:
        raise Refused("usage: notices.py remove ID")
    with editing() as rows:
        if not any(r["id"] == argv[0] for r in rows):
            raise Refused("there is no message called %s" % argv[0])
        rows[:] = [r for r in rows if r["id"] != argv[0]]
    return argv[0]


# what a session has heard

def seen_path(sid):
    return os.path.join(STATE, re.sub(r"[^A-Za-z0-9-]", "_", sid)[:40])


def seen(path):
    """When the session started, and what it heard. No file means it was running before this existed."""
    try:
        with open(path) as f:
            d = json.load(f)
        return {"started": float(d.get("started") or 0), "heard": list(d.get("heard") or [])}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"started": 0.0, "heard": []}


def heard_by():
    """How many sessions heard each message."""
    n = {}
    with contextlib.suppress(OSError):
        for name in os.listdir(STATE):
            for i in seen(os.path.join(STATE, name))["heard"]:
                n[i] = n.get(i, 0) + 1
    return n


def rows_out():
    n = heard_by()
    return [dict(r, live=live(r), heard=n.get(r["id"], 0)) for r in read()]


def ends(epoch):
    return time.strftime("%a %-d %b, %H:%M", time.localtime(epoch))


@contextlib.contextmanager
def hearing():
    """One session hears at a time, so tool calls that end together do not each tell it the same thing."""
    os.makedirs(STATE, exist_ok=True)
    fd = os.open(STATE, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def tell(sid, cwd, source=None):
    """What this session has not heard yet, marked as heard. `source` is how it is starting, when it is."""
    me = seen(seen_path(sid))
    # A resumed session was closed until now; a compacted one kept running.
    if source and (source == "resume" or not os.path.exists(seen_path(sid))):
        me["started"] = now()
    said = []
    for r in read():
        if r["id"] in me["heard"] or not live(r) or (r.get("now") and me["started"] > r["at"]):
            continue
        said.append('[owner message] From the owner, to every agent: "%s"%s' % (r["words"], " Holds until %s." % ends(r["until"]) if r.get("until") and not r.get("now") else ""))
        me["heard"].append(r["id"])
    for mark, line in leftovers.due(cwd):
        if mark not in me["heard"]:
            said.append(line)
            me["heard"].append(mark)
    tmp = seen_path(sid) + ".tmp"
    with open(tmp, "w") as f:      # rewritten even when nothing was said: hook-tool compares its age with the store's
        json.dump(me, f)
    os.replace(tmp, seen_path(sid))
    if source:
        for name in os.listdir(STATE):
            p = os.path.join(STATE, name)
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(p) > 30 * 86400:
                    os.remove(p)
    return "\n".join(said)


def hook(cmd):
    if os.path.exists(MUTE) or not (os.path.exists(STORE) or os.path.exists(leftovers.STORE)):
        return
    payload = {}
    if cmd != "hook-prompt":
        with contextlib.suppress(ValueError):
            payload = json.load(sys.stdin)
    sid = payload.get("session_id") or os.environ.get("CLAUDE_HINT_SID") or ""
    if not sid or payload.get("agent_id"):   # a sub-agent shares its parent's id and would use up its hearing
        return
    with hearing():
        text = tell(sid, payload.get("cwd") or os.getcwd(), (payload.get("source") or "startup") if cmd == "hook-start" else None)
    if not text:
        return
    if cmd == "hook-start":
        print(json.dumps({"additionalContext": text}))
    elif cmd == "hook-tool":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    else:
        print(text)


def main(argv):
    cmd, rest = (argv[0] if argv else "list"), argv[1:]
    if cmd in ("hook-start", "hook-prompt", "hook-tool"):
        hook(cmd)
        return 0
    if cmd == "json":
        print(json.dumps({"notices": rows_out()}, ensure_ascii=False))
        return 0
    if cmd == "list":
        for r in rows_out():
            when = "ended" if not r["live"] else "until " + ends(r["until"]) if r.get("until") else "no end"
            print("%-16s %-8s %-24s heard by %-3d %s" % (r["id"], "one-off" if r.get("now") else "saved", when, r["heard"], r["words"]))
        if not read():
            print("No messages.")
        return 0
    if cmd in ("add", "remove"):
        try:
            print({"add": add, "remove": remove}[cmd](rest))
            return 0
        except Refused as e:
            print("notices: %s" % (str(e).replace("the leans are", "messages to every agent are")), file=sys.stderr)
            return 2
    print(__doc__.strip())
    return 0 if cmd in ("-h", "--help", "help") else 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

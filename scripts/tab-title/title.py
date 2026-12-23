#!/usr/bin/env python3
"""The terminal tab says two things: how a session is doing, and which one it is.

One symbol, then one short name, so a row of tabs can be read at a glance. The hooks
call it when a turn starts, ends, fails or stops on a question. An agent can also set
the state by hand, and that holds until the next message arrives.

Guide: features/tab-title.md
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~/.claude")
sys.path.insert(0, os.path.join(HOME, "scripts", "hooks"))
sys.path.insert(0, os.path.join(HOME, "scripts", "keepwarm"))

SESSIONS = os.environ.get("TAB_SESSIONS_DIR") or os.path.join(HOME, "sessions")
STATE_DIR = os.environ.get("TAB_STATE_DIR") or "/tmp/claude-tab"

STATES = {
    "new": ("", "Nothing asked yet"),
    "work": ("⠿", "Working"),
    "job": ("◌", "Its own job is running"),
    "agent": ("⇄", "Another agent has the next step"),
    "needs": ("🟠", "Needs you: stuck"),
    "yours": ("🟡", "Waiting on you: not stuck"),
    "done": ("✓", "Finished"),
    "saved": ("■", "Saved with core-dump: safe to close"),
    "paused": ("⏸", "Usage limit reached"),
    "failed": ("✕", "Failed"),
}
OLD_STATUS = {"ok": "done", "error": "failed", "blocked": "needs", "idle": "yours"}

WORD_MAX = 12
PARTS_MAX = 10
ASK_FRESH_S = 3600
WATCH_S = 6 * 3600
TAIL_BYTES = 3_000_000

# The command itself has to be the test or build: `ls a.test.py` and a commit about "make" are neither.
TESTBUILD = re.compile(
    r"(?:^|[;|&]\s*|\s--\s+)(?:\w+=\S+\s+)*(?:"
    r"npm (?:run )?(?:test|build)|(?:go|cargo|swift) (?:build|test)|(?:uv run |python3? -m )?pytest|"
    r"(?:npx |bunx |\S*/)?(?:vitest|jest|tsc|webpack|vite build)\b|make\b|bun (?:--\S+ )*test|"
    r"(?:(?:ba|z)?sh|python3?|node|bun|uv run)\s+(?:-\S+\s+)*\S*(?:\.test\.|tests\.sh)|\S*tests\.sh)", re.M)


# names

def parts_of(name):
    return [p for p in re.split(r"[-_\s/.]+", name) if p]


def short(name, keep=1):
    """The name as the tab shows it: whole when it is short, else its first part or parts."""
    parts = parts_of(name)
    if not parts:
        return "claude"
    if len(parts) == 1 or len(name) <= PARTS_MAX:
        return name.strip("-_ ./")[:WORD_MAX]
    while keep < len(parts) and len("-".join(parts[:keep])) < 2:
        keep += 1
    return "-".join(p[:WORD_MAX] for p in parts[:keep])


def full_name(row):
    """The owner's name for the session, or its folder when nobody named it."""
    if row.get("nameSource") == "user" and row.get("name"):
        return row["name"]
    return os.path.basename((row.get("cwd") or "").rstrip("/")) or "claude"


def tab_name(row, others):
    """The shortest name no other open tab is showing."""
    mine = full_name(row)
    taken = {full_name(o) for o in others} - {mine}
    for keep in range(1, len(parts_of(mine)) + 1):
        name = short(mine, keep)
        if name not in {short(t) for t in taken}:
            return name
    return mine[:WORD_MAX * 2]


# sessions and their terminals

def session_rows():
    rows = []
    for f in glob.glob(os.path.join(SESSIONS, "*.json")):
        try:
            row = json.load(open(f))
        except (OSError, ValueError):
            continue
        if isinstance(row, dict) and row.get("sessionId") and row.get("pid"):
            rows.append(row)
    return rows


def with_ttys(rows):
    """Only the sessions that are alive in a terminal, each with the terminal it is in."""
    if os.environ.get("TAB_SESSIONS_DIR"):
        return [r for r in rows if r.get("tty")]
    if not rows:
        return []
    out = subprocess.run(["ps", "-o", "pid=,tty=", "-p", ",".join(str(r["pid"]) for r in rows)],
                         capture_output=True, text=True).stdout
    ttys = dict(line.split()[:2] for line in out.splitlines() if len(line.split()) >= 2)
    live = []
    for r in rows:
        tty = ttys.get(str(r["pid"]), "??")
        if tty.startswith("tty"):
            live.append(dict(r, tty="/dev/" + tty))
    return live


def state_path(sid):
    return os.path.join(STATE_DIR, sid + ".json")


def load(sid):
    try:
        return json.load(open(state_path(sid)))
    except (OSError, ValueError):
        return {}


def save(sid, st):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = "%s.%d" % (state_path(sid), os.getpid())
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, state_path(sid))


def compose(state, name):
    return (STATES[state][0] + " " + name).strip()


def show(sid, state, by_hand=False):
    """Record the state and write it into the session's own terminal tab."""
    rows = with_ttys(session_rows())
    row = next((r for r in rows if r["sessionId"] == sid), None)
    if not row:
        return None
    title = compose(state, tab_name(row, [r for r in rows if r is not row]))
    title = "".join(c for c in title if c.isprintable())
    stamp = time.time()
    save(sid, {"state": state, "title": title, "by_hand": by_hand, "at": stamp})
    try:
        with open(row["tty"], "w") as tty:
            tty.write("\033]0;%s\007" % title)
    except OSError:
        pass
    return stamp


# how the turn ended

def tail_rows(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("message"), dict):
            yield row


def last_test_failed(path):
    """Did the turn end on a red test or build? Later green runs clear it."""
    failed, runs = False, set()
    for row in tail_rows(path):
        content = row["message"].get("content")
        if row.get("type") == "user" and (isinstance(content, str) or any(
                isinstance(p, dict) and p.get("type") == "text" for p in content or [])):
            failed, runs = False, set()
        for p in content if isinstance(content, list) else []:
            if not isinstance(p, dict):
                continue
            if p.get("type") == "tool_use" and TESTBUILD.search(str((p.get("input") or {}).get("command", ""))):
                runs.add(p.get("id"))
            elif p.get("type") == "tool_result" and p.get("tool_use_id") in runs:
                failed = bool(p.get("is_error"))
    return failed


def asked_an_agent(sid):
    """Is a question this session sent in the last hour still open with a live session?"""
    try:
        r = subprocess.run([os.path.expanduser("~/.local/bin/claude-ipc"), "asks", "--all", "--json"],
                           capture_output=True, text=True, timeout=5)
        asks = json.loads(r.stdout)["asks"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False
    names = {a["to_alias"] for a in asks if a.get("to_sid") == sid}
    names |= {full_name(r) for r in session_rows() if r["sessionId"] == sid}
    return any(a.get("from_alias") in names and a.get("to_sid") and a["to_sid"] != sid
               and a.get("age_s", ASK_FRESH_S) < ASK_FRESH_S for a in asks)


def ending(text):
    """What the last reply says about who moves next: needs, yours, saved or None."""
    import keepwarm
    said = keepwarm.declared_default(text)
    if said and said["kind"] == "hold" and not said.get("done"):
        return "needs"
    if re.search(r"^[│┃]\s+🟠 ", text, re.M):
        return "needs"
    if "💾 core-dump" in text:
        return "saved"
    if re.search(r"^[│┃]\s+🟡 Waiting on you", text, re.M):
        return "yours"
    if said and said["kind"] == "act":
        return "yours"
    last = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    return "needs" if last and last[-1].rstrip(" *_`)").endswith("?") else None


def derive(inp):
    """The state a finished turn leaves behind."""
    import keepwarm
    said = ending(str(inp.get("last_assistant_message") or ""))
    if said == "needs":
        return said
    if keepwarm.background_live(inp):
        return "job"
    if asked_an_agent(inp.get("session_id", "")):
        return "agent"
    if said:
        return said
    return "failed" if last_test_failed(inp.get("transcript_path") or "") else "done"


# hook events

def on_prompt(sid, inp):
    if not str(inp.get("prompt") or "").lstrip().startswith("Keep-warm wake"):
        show(sid, "work")


def on_stop(sid, inp):
    st = load(sid)
    if st.get("by_hand") and st.get("state") != "work":
        return
    if re.fullmatch(r"\W*warm\W*", str(inp.get("last_assistant_message") or ""), re.I):
        return
    show(sid, derive(inp))


def on_needs(sid, inp):
    """A question or an approval is on screen. Nothing reports the answer, so a small
    watcher stays until the session writes again and then puts Working back."""
    path = inp.get("transcript_path") or ""
    size = os.path.getsize(path) if os.path.exists(path) else 0
    stamp = show(sid, "needs")
    if stamp:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "watch", sid, path, str(size), str(stamp)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def watch(sid, path, size, stamp):
    until = time.time() + WATCH_S
    settled = False
    while time.time() < until:
        time.sleep(2)
        if load(sid).get("at") != float(stamp) or not os.path.exists(path):
            return
        now = os.path.getsize(path)
        # The question itself is written to the transcript just after the hook runs.
        if not settled:
            settled, size = True, now
        elif now > int(size):
            show(sid, "work")
            return


def on_failure(sid, inp):
    show(sid, "paused" if inp.get("error") == "rate_limit" else "failed")


def on_start(sid, inp):
    if inp.get("source") != "compact":
        show(sid, "new")


EVENTS = {"prompt": on_prompt, "stop": on_stop, "needs": on_needs, "failure": on_failure, "start": on_start}


# by hand

USAGE = """tab-title: one symbol and one short name on the terminal tab

  tab-title.sh show            every open tab
  tab-title.sh list            the symbols
  tab-title.sh state <name>    set this session's state until the next message

Rename a session with /rename. Guide: ~/.claude/features/tab-title.md"""


def main(argv):
    verb = argv[0] if argv else ""
    if verb == "hook" and len(argv) > 1 and argv[1] in EVENTS:
        try:
            inp = json.load(sys.stdin)
        except ValueError:
            return 0
        if inp.get("session_id"):
            EVENTS[argv[1]](inp["session_id"], inp)
    elif verb == "watch":
        watch(*argv[1:5])
    elif verb == "list":
        for name, (mark, words) in STATES.items():
            print("%s\t%-7s %s" % (mark, name, words))
    elif verb == "show":
        for r in sorted(with_ttys(session_rows()), key=lambda r: r["tty"]):
            print("%s\t%s" % (os.path.basename(r["tty"]), load(r["sessionId"]).get("title", "not set yet")))
    elif verb in ("state", "status") and len(argv) > 1:
        name = OLD_STATUS.get(argv[1], argv[1])
        if name in STATES:
            show(os.environ.get("CLAUDE_CODE_SESSION_ID", ""), name, by_hand=True)
        elif verb == "state":
            print("No such state: %s. One of: %s" % (name, " ".join(STATES)), file=sys.stderr)
            return 2
    elif verb not in ("status", "mode", "intent", "focus", "set", "glyph", "refresh", "raw", "fix", "check", "get"):
        print(USAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

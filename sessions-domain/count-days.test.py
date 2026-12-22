#!/usr/bin/env python3
"""Checks for count-days.py against small transcripts this file writes, plus its hook into extract-events.py."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "count-days.py")
EXTRACT = os.path.join(HERE, "extract-events.py")
HOOKS_RS = os.path.expanduser("~/Code/Claude/i-dream/src/hooks.rs")
GLOSSARY = os.path.join(os.path.dirname(HERE), "GLOSSARY.md")
fails = []
ENV = dict(os.environ, TZ="Asia/Kolkata")


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + detail))
    if not cond:
        fails.append(name)


class Fixture:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="count-days-test-")
        self.projects = os.path.join(self.root, "projects")
        self.out = os.path.join(self.root, "out")
        os.makedirs(os.path.join(self.projects, "-p-demo"))
        self.n = 0

    def path(self, sid):
        return os.path.join(self.projects, "-p-demo", sid + ".jsonl")

    def uid(self):
        self.n += 1
        return "u%04d" % self.n

    def write(self, sid, rows, mode="w", entrypoint="cli", cwd="/Users/x/proj"):
        with open(self.path(sid), mode) as f:
            for r in rows:
                if isinstance(r, str):
                    f.write(r + "\n")
                    continue
                r = dict(r, entrypoint=entrypoint, cwd=cwd, sessionId=sid)
                f.write(json.dumps(r, separators=(",", ":")) + "\n")   # compact, as Claude Code writes it

    def user(self, ts, text, **kw):
        return dict(type="user", uuid=self.uid(), timestamp=ts, message={"role": "user", "content": text}, **kw)

    def result(self, ts, tool_id, text, error=False):
        block = {"type": "tool_result", "tool_use_id": tool_id, "content": text, "is_error": error}
        return dict(type="user", uuid=self.uid(), timestamp=ts, message={"role": "user", "content": [block]})

    def assistant(self, ts, mid, tools, usage=None, model="claude-x"):
        blocks = [{"type": "tool_use", "id": t[0], "name": t[1], "input": t[2]} for t in tools]
        return dict(type="assistant", uuid=self.uid(), timestamp=ts,
                    message={"id": mid, "model": model, "role": "assistant", "content": blocks,
                             "usage": usage or {"input_tokens": 10, "output_tokens": 20,
                                                "cache_creation_input_tokens": 30, "cache_read_input_tokens": 40}})

    def queued(self, ts, text, kind):
        return dict(type="attachment", uuid=self.uid(), timestamp=ts,
                    attachment={"type": "queued_command", "prompt": text, "origin": {"kind": kind}})

    def run(self, *extra):
        return subprocess.run([sys.executable, os.environ.get("COUNT_DAYS_SCRIPT", SCRIPT), "run",
                               "--projects", self.projects, "--root", self.out, *extra],
                              capture_output=True, text=True, env=ENV)

    def rows(self):
        try:
            with open(os.path.join(self.out, "days.jsonl")) as f:
                return [json.loads(line) for line in f]
        except OSError:
            return []


D1, D2, D3 = "2026-03-01", "2026-03-02", "2026-03-03"
fx = Fixture()
dup = fx.user("2026-03-01T06:00:30.000Z", "this row is written twice and must count once")
NO_TOKENS = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
edit = lambda i, ts: fx.assistant(ts, "m-edit-%d" % i, [("t-edit-%d" % i, "Edit", {"file_path": "/x/a.py"})], usage=NO_TOKENS)
session_a = [
    fx.user("2026-03-01T06:00:00.000Z", "please build the first thing for me now"),
    dup,
    dup,
    "{this line is cut off and is not json",
    # one message id spread over two rows: tokens count once, both tool calls count
    fx.assistant("2026-03-01T06:01:00.000Z", "m1", [("t1", "Bash", {"command": "bash ~/.claude/scripts/atone.sh add --slug x"})]),
    fx.assistant("2026-03-01T06:01:01.000Z", "m1", [("t2", "Agent", {"model": "sonnet", "prompt": "p"})]),
    fx.result("2026-03-01T06:02:00.000Z", "t1", "recorded mist-20260301-060100-ab and mentioned mist-20250101-000000-cd"),
    fx.result("2026-03-01T06:02:01.000Z", "t2", "PreToolUse:Bash hook error: [chaining] This command chains", error=True),
    fx.result("2026-03-01T06:02:02.000Z", "t2", "Exit code 1\nboom", error=True),
    fx.user("2026-03-01T06:03:00.000Z", "[Request interrupted by user]"),
    fx.user("2026-03-01T06:03:10.000Z", "<task-notification>done</task-notification>"),
    fx.user("2026-03-01T06:03:20.000Z", "Another Claude session sent a message:\nhello"),
    fx.user("2026-03-01T06:03:30.000Z", "caveat", isMeta=True),
    fx.user("2026-03-01T06:03:40.000Z", "<bash-input>ls</bash-input>"),
    fx.user("2026-03-01T06:04:00.000Z", "No, that is wrong. Try again and be careful. You stupid thing"),
    fx.user("2026-03-01T06:04:30.000Z", "Is that wrong? Tell me what you did there"),
    fx.queued("2026-03-01T06:05:00.000Z", "keep going and do not stop please now", "human"),
    fx.queued("2026-03-01T06:05:10.000Z", "<task-notification>x</task-notification>", "task-notification"),
    fx.user("2026-03-01T06:06:00.000Z", "please build the first thing for me now thanks"),
    edit(1, "2026-03-01T06:07:00.000Z"), edit(2, "2026-03-01T06:07:10.000Z"), edit(3, "2026-03-01T06:07:20.000Z"),
    # day two: a 5 minute gap counts, a 25 minute gap does not
    fx.user("2026-03-02T06:00:00.000Z", "second day opens with a different request entirely"),
    fx.assistant("2026-03-02T06:05:00.000Z", "m2", [("t3", "Read", {"file_path": "/x/b.py"})], model="claude-y"),
    fx.assistant("2026-03-02T06:30:00.000Z", "m3", [("t4", "Read", {"file_path": "/x/b.py"})], model="claude-y"),
    # 19:30Z is half past midnight in Kolkata: the third local day, the second UTC day
    fx.user("2026-03-02T19:30:00.000Z", "third day starts after local midnight"),
]
fx.write("aaaa-a", session_a)
fx.write("bbbb-b", [fx.user("2026-03-01T07:00:00.000Z", "a different session with one owner turn")])
fx.write("cccc-c", [fx.user("2026-03-01T07:00:00.000Z", "headless run nobody typed")], entrypoint="sdk-cli")
fx.write("dddd-d", [fx.user("2026-03-01T07:00:00.000Z", "a seat in a scratch folder")], cwd="/private/tmp/seat/scratchpad")

first = fx.run()
check("first run exits 0", first.returncode == 0, first.stderr)
rows = {r["key"]: r for r in fx.rows()}
a1, a2, a3 = (rows.get("aaaa-a:" + d) for d in (D1, D2, D3))
check("a session across three local days gives three rows",
      sorted(k for k in rows if k.startswith("aaaa-a:")) == ["aaaa-a:" + d for d in (D1, D2, D3)], str(sorted(rows)))
check("headless and seat transcripts get no rows", not any(k[:4] in ("cccc", "dddd") for k in rows), str(sorted(rows)))
check("another session keeps its own row", "bbbb-b:" + D1 in rows)

a1 = a1 or {}
# turns: the first build request, the duplicated row once, the correction, the question, the queued
# human prompt and the repeat; not the interrupt, task notification, relayed message, meta row or ! line
check("machine prompts, tool results and shell lines are not owner turns", a1.get("owner_turns") == 6, str(a1.get("owner_turns")))
check("an interrupt is counted apart from turns", a1.get("interrupts") == 1)
check("a duplicated uuid counts once", a1.get("tools", {}).get("Bash") == 1 and a1.get("rows") == 20, str(a1.get("rows")))
check("a broken line is skipped and the rest still counted", a1.get("owner_turns") == 6 and a2 is not None)
check("a statement that says wrong counts as a correction, a question does not", a1.get("corrections") == 1, str(a1.get("corrections")))
check("a steering word is counted by word", a1.get("steer") == {"stupid": 1}, str(a1.get("steer")))
check("a near copy of an earlier owner message is a repeat", a1.get("repeats") == 1, str(a1.get("repeats")))
check("tools counted by name, one message spread over rows still counts each call",
      a1.get("tools") == {"Agent": 1, "Bash": 1, "Edit": 3}, str(a1.get("tools")))
check("tool errors exclude hook blocks, hook blocks are named by tag",
      a1.get("tool_errors") == 1 and a1.get("hook_blocks") == {"PreToolUse:Bash:chaining": 1},
      "%s %s" % (a1.get("tool_errors"), a1.get("hook_blocks")))
check("three edits to one file make one hot file", a1.get("hot_edit_files") == 1)
check("an id the session made is listed, one it only mentioned is not", a1.get("atones") == ["mist-20260301-060100-ab"], str(a1.get("atones")))
check("a sub-agent dispatch is counted by model", a1.get("dispatches") == {"sonnet": 1}, str(a1.get("dispatches")))
check("tokens count once per message id", (a1.get("tokens") or {}).get("claude-x") == {"in": 10, "out": 20, "cw": 30, "cr": 40}, str(a1.get("tokens")))
check("minutes sum gaps under ten minutes only", (a2 or {}).get("minutes") == 5.0, str((a2 or {}).get("minutes")))
check("a message after local midnight lands on the next local day", (a3 or {}).get("owner_turns") == 1)

before = os.stat(os.path.join(fx.out, "days.jsonl")).st_mtime_ns
state_path = os.path.join(fx.out, "_days-state.json")
os.utime(state_path, (1, 1))
second = fx.run()
check("a run with nothing changed reads nothing and rewrites nothing",
      "0 transcript(s) read" in second.stdout and os.stat(os.path.join(fx.out, "days.jsonl")).st_mtime_ns == before,
      second.stdout + second.stderr)
check("a run with nothing new still marks its state file, which the daily check reads", os.stat(state_path).st_mtime > 1)

b_line_before = [json.dumps(r) for r in fx.rows() if r["session"] == "bbbb-b"]
fx.write("aaaa-a", [fx.user("2026-03-04T06:00:00.000Z", "a fourth day arrives by appending to the file")], mode="a")
third = fx.run()
rows_after = fx.rows()
check("an appended transcript gains a row and only it is read",
      "1 transcript(s) read" in third.stdout and sum(1 for r in rows_after if r["session"] == "aaaa-a") == 4,
      third.stdout + third.stderr)
check("other sessions' rows are left alone", [json.dumps(r) for r in rows_after if r["session"] == "bbbb-b"] == b_line_before)
check("the earlier days of the grown session are unchanged", {r["key"]: r for r in rows_after}.get("aaaa-a:" + D1) == a1)

if os.path.exists("/usr/bin/python3"):
    old_py = subprocess.run(["/usr/bin/python3", SCRIPT, "run", "--projects", fx.projects,
                             "--root", os.path.join(fx.root, "out39")], capture_output=True, text=True, env=ENV)
    same = open(os.path.join(fx.root, "out39", "days.jsonl")).read() == open(os.path.join(fx.out, "days.jsonl")).read() \
        if old_py.returncode == 0 else False
    check("the system python the daemon uses gives the same rows", same, old_py.stderr[-300:])

week = subprocess.run([sys.executable, SCRIPT, "week", "--root", fx.out, "--end", "2026-03-04", "--days", "7"],
                      capture_output=True, text=True, env=ENV)
total_line = [ln for ln in week.stdout.splitlines() if ln.startswith("total")]
check("week prints a table whose total row sums the rows",
      week.returncode == 0 and "p-demo" in week.stdout and total_line and total_line[0].split()[2] == "10",
      week.stdout + week.stderr)

home = tempfile.mkdtemp(prefix="count-days-home-")
os.makedirs(os.path.join(home, ".claude", "projects", "-p-demo"))
shutil.copy(fx.path("bbbb-b"), os.path.join(home, ".claude", "projects", "-p-demo", "bbbb-b.jsonl"))
hook_env = dict(ENV, HOME=home)
ok_run = subprocess.run([sys.executable, EXTRACT], capture_output=True, text=True, env=hook_env)
check("extract-events runs count-days and prints its own summary line",
      ok_run.returncode == 0 and ok_run.stdout.startswith("sessions-domain: 1 new session(s) extracted")
      and os.path.exists(os.path.join(home, ".claude", "sessions-domain", "days.jsonl")), ok_run.stdout + ok_run.stderr)
shutil.copy(fx.path("aaaa-a"), os.path.join(home, ".claude", "projects", "-p-demo", "aaaa-a.jsonl"))
os.remove(os.path.join(home, ".claude", "sessions-domain", "days.jsonl"))
os.makedirs(os.path.join(home, ".claude", "sessions-domain", "days.jsonl"))
bad_run = subprocess.run([sys.executable, EXTRACT], capture_output=True, text=True, env=hook_env)
check("a failing count-days warns and extract-events still prints its summary and exits 0",
      bad_run.returncode == 0 and bad_run.stdout.startswith("sessions-domain: 1 new session(s) extracted")
      and "warn: count-days failed" in bad_run.stderr, bad_run.stdout + bad_run.stderr)

if os.path.exists(HOOKS_RS):
    src = open(HOOKS_RS).read()
    block = src.split("correction_re = re.compile(", 1)[1].split("re.IGNORECASE", 1)[0]
    theirs = "".join(re.findall(r'r?"([^"]*)"', block))
    with open(SCRIPT) as f:
        mine_src = f.read()
    mblock = mine_src.split("CORRECTION_RE = re.compile(", 1)[1].split("re.IGNORECASE", 1)[0]
    mine = "".join(re.findall(r'r?"([^"]*)"', mblock))
    check("the correction pattern is the one the live hook uses", theirs == mine and len(mine) > 100, "hook: %s\nhere: %s" % (theirs, mine))
else:
    print("skip the correction pattern drift check: hooks.rs not found")

glossary = open(GLOSSARY).read().split("## The principal", 1)[1].split("The asymmetry", 1)[0].lower()
sys.path.insert(0, HERE)
steer = re.findall(r'STEER_WORDS = \(([^)]*)\)', open(SCRIPT).read())[0]
missing = [w for w in re.findall(r'"(\w+)"', steer) if w not in glossary]
check("every steering word appears in the glossary table", not missing, str(missing))

shutil.rmtree(fx.root, ignore_errors=True)
shutil.rmtree(home, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)

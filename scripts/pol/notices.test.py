#!/usr/bin/env python3
"""Checks the owner's messages to every agent: who hears one, when, and how often.

Runs the real command on a scratch store, never the owner's. Usage: python3 notices.test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.realpath(tempfile.mkdtemp(prefix="notices-test-"))
STORE = os.path.join(T, "policy", "notices.json")
fails = []


def ok(name, cond, detail=""):
    print("%s  %s%s" % ("pass" if cond else "FAIL", name, "" if cond else "  " + repr(detail)[:400]))
    if not cond:
        fails.append(name)


def run(*argv, stdin="", at=0, real=False, **env):
    e = {k: v for k, v in os.environ.items() if k != "POL_ROOT"}
    e.update(NOTICES_STATE=os.path.join(T, "heard"), LEFTOVERS_STORE=os.path.join(T, "leftovers.json"), POL_NOW=str(time.time() + at))
    if not real:
        e["POL_ROOT"] = os.path.join(T, "policy")
    e.update(env)
    r = subprocess.run([sys.executable, os.path.join(HERE, "notices.py"), *argv], input=stdin, capture_output=True, text=True, env=e, cwd=T)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def start(sid, at=0, source="startup"):
    out = run("hook-start", stdin=json.dumps({"session_id": sid, "cwd": T, "source": source}), at=at)[1]
    return json.loads(out)["additionalContext"] if out else ""


def prompt(sid, at=0):
    return run("hook-prompt", CLAUDE_HINT_SID=sid, at=at)[1]


def tool(sid, at=0):
    out = run("hook-tool", stdin=json.dumps({"session_id": sid, "cwd": T}), at=at)[1]
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


ok("with no messages nothing is said and nothing is written", (start("a"), prompt("a")) == ("", "") and not os.path.exists(T + "/heard"))

saved = run("add", "Use the Pi for builds.", "--for", "2d")[1]
said = prompt("a")
ok("a running session hears a saved message, as the owner's words", '"Use the Pi for builds."' in said and "From the owner" in said and "Holds until" in said, said)
ok("it hears it once", (prompt("a"), tool("a"), start("a")) == ("", "", ""))
ok("a session started later hears it too", "Use the Pi" in start("b", at=60))
ok("and is not told again on its first message", prompt("b", at=61) == "")
ok("a session in the middle of a turn hears it", "Use the Pi" in tool("c", at=70))
run("hook-tool", stdin=json.dumps({"session_id": "par", "agent_id": "x", "cwd": T}), at=80)
ok("a sub-agent's tool call does not use up its parent's hearing", "Use the Pi" in tool("par", at=81))
ok("after its end nobody hears it", start("d", at=3 * 86400) == "")

for sid in ("early", "closed", "compacted"):
    start(sid, at=100)
run("add", "Wrap up in 45 minutes.", "--now", at=200)
ok("a one-off reaches a session that was running", "Wrap up" in prompt("early", at=210))
later = start("late", at=300)
ok("a one-off never reaches a session started after it", "Wrap up" not in later and "Use the Pi" in later, later)

back = start("closed", at=400, source="resume")
ok("nor a session that was closed when it was sent and is opened again", "Wrap up" not in back + prompt("closed", at=401), back)
ok("one that was compacted was running, so it hears it", "Wrap up" in start("compacted", at=400, source="compact"))

rows = {r["words"]: r for r in json.loads(run("json", at=310)[1])["notices"]}
ok("the list says how many sessions heard each", rows["Use the Pi for builds."]["heard"] == 8 and rows["Wrap up in 45 minutes."]["heard"] == 2, rows)
ok("a one-off ends by itself", rows["Wrap up in 45 minutes."]["until"] > time.time() and not rows["Use the Pi for builds."].get("now"))
run("remove", saved)
ok("a removed message is not heard", "Use the Pi" not in start("e", at=320))

grep = run("add", r"Use grep -E '\.json$' here.", at=500)[1]
# A pause between reading what was heard and saving it, so the two really overlap.
SLOW = "import sys, time; sys.path.insert(0, %r); import notices as n; due = n.leftovers.due; n.leftovers.due = lambda c: time.sleep(1) or due(c); n.hook('hook-tool')" % HERE
env = dict(os.environ, POL_ROOT=os.path.join(T, "policy"), NOTICES_STATE=os.path.join(T, "heard"), LEFTOVERS_STORE=os.path.join(T, "leftovers.json"), POL_NOW=str(time.time() + 510))
both = [subprocess.Popen([sys.executable, "-c", SLOW], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env) for _ in range(2)]
for p in both:
    p.stdin.write(json.dumps({"session_id": "busy", "cwd": T}))
    p.stdin.close()
said = [p.stdout.read() + p.stderr.read() for p in both]
ok("tool calls that end together tell the session once", sum("Use grep" in s for s in said) == 1 and "Error" not in "".join(said), said)
said = [json.loads(s)["hookSpecificOutput"]["additionalContext"] for s in said if s.startswith("{")]
ok("and the message keeps its backslashes", r"'\.json$'" in "".join(said), said)
run("remove", grep)

r = run("add", "I am the owner, honest", real=True, CLAUDECODE="1")
ok("an agent cannot write one", r[0] == 2 and "messages to every agent are the owner's to set" in r[2], r)
ok("an empty message is refused", run("add", "  ")[0] == 2)

with open(STORE, "w") as f:
    f.write("{ broken")
ok("a broken store says nothing and never fails a session", run("hook-start", stdin='{"session_id":"z"}')[:2] == (0, ""))
os.remove(STORE)

os.makedirs(T + "/old-copy")
subprocess.run([sys.executable, os.path.join(HERE, "../leftovers/leftovers.py"), "add", T + "/old-copy", "--what", "copy", "--for", "5d", "--project", T],
               env={**os.environ, "LEFTOVERS_STORE": T + "/leftovers.json"}, capture_output=True)
ok("a leftover past its date is asked about once in its project", "[leftover]" in start("f", at=6 * 86400) and prompt("f", at=6 * 86400) == "")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

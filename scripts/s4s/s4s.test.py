"""Checks who gets the screen and when, on a made-up clock, then one whole turn through the real command.

The whole turn uses a stand-in listener and a stand-in claude-ipc, so no real input is made and nobody is messaged.
Run: python3 ~/.claude/scripts/s4s/s4s.test.py
"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

loader = importlib.machinery.SourceFileLoader("s4s", os.path.join(HERE, "s4s"))
spec = importlib.util.spec_from_loader("s4s", loader)
s = importlib.util.module_from_spec(spec)
loader.exec_module(s)

T = 1_000_000.0


def refused(do):
    try:
        do()
    except s.Refused as e:
        return str(e)
    return ""


def person(here=False, last=T - 9999):
    return {"here": here, "last": last, "locked": False}


def desk(*names, secs=600, here=False):
    """A state with these agents waiting, in order, and nobody at the counter."""
    state = {**s.fresh(), "owner": person(here)}
    for n, name in enumerate(names, 1):
        s.ask(state, name, n, secs, "test", T - 60)
    return state


def run(state, t, dead=()):
    return s.step(state, t, lambda pid: pid not in dead)


def held(secs=600):
    state = desk("lm", "dream", secs=secs)
    run(state, T)
    s.take(state, "lm", T)
    return state


# The owner.
o = person(here=True, last=T)
s.tick(o, T + 299)
early = o["here"]
s.tick(o, T + 300)
expect("five minutes without input is away, and not a second sooner", early and not o["here"])
for i in range(40):
    s.sense(o, "move", T + 400 + i / 2)
expect("a mouse moved for 20 seconds does not bring an away owner back, and is kept as a nudge", not o["here"] and o["nudge"] == T + 419.5)
for i in range(6):
    s.sense(o, "act", T + 500 + i)
at_five = o["here"]
s.sense(o, "act", T + 505.5)
expect("typing for over five seconds does, and exactly five does not", not at_five and o["here"])
o = person()
for t in (0, 1, 6, 7, 12, 13):
    s.sense(o, "act", T + t)
expect("separate short bursts do not add up to being back", not o["here"])
o = person(here=True, last=T)
s.tick(o, T + 5000, busy="zoom.us")
expect("a call that keeps the screen on counts as here, however long the hands are still", o["here"])

# Turns.
state = desk("lm", "dream", here=True)
expect("nobody is offered the screen while the owner is here", run(state, T) == [] and not state["offer"])
state["owner"]["here"] = False
told = run(state, T)
expect("once they are away the first in the queue is told, and only the first", [w for w, _ in told] == ["lm"] and run(state, T + 1) == [])
expect("the second cannot jump in", "not your turn" in refused(lambda: s.take(state, "dream", T)))
s.take(state, "lm", T)
expect("a turn runs from when it is taken", state["slot"]["end"] == T + 600 and [e["who"] for e in state["queue"]] == ["dream"])
expect("the end cannot move early in the turn", "Too early" in refused(lambda: s.extend(state, "lm", 120, T + 500)))
s.extend(state, "lm", 120, T + 545)
expect("in the last tenth it can", state["slot"]["end"] == T + 720)
expect("but never past the longest turn", "at most" in refused(lambda: s.extend(state, "lm", 1200, T + 700)))
told = run(state, T + 720)
expect("at the end the holder is told to stop and the next agent gets its offer", [w for w, _ in told] == ["lm", "dream"] and not state["slot"])

state = held()
told = run(state, T + 5, dead={1})
expect("a holder that died frees the screen for the next", not state["slot"] and [w for w, _ in told] == ["dream"])

state = held()
state["owner"]["here"] = True
told = run(state, T + 100)
expect("the owner coming back ends the turn and offers it to nobody", [w for w, _ in told] == ["lm"] and not state["slot"] and not state["offer"])
expect("the holder that was cut off is first again, for the time it had left", state["queue"][0]["who"] == "lm" and state["queue"][0]["secs"] == 500)
expect("and it is told why it no longer holds the screen", "owner is back" in refused(lambda: s.mine(state, "lm")))

state = held()
state["owner"]["locked"] = True
run(state, T + 1)
expect("a locked screen ends the turn", not state["slot"])
state = desk("lm")
del state["owner"]["locked"]
expect("nothing is handed out before the listener has reported once", run(state, T) == [])

# Not now.
state = desk("lm", "dream")
run(state, T)
expect("a snooze is five minutes at most", "At most" in refused(lambda: s.snooze(state, "lm", 301, T)))
s.snooze(state, "lm", 120, T)
expect("while one snoozes the next is offered the screen", [w for w, _ in run(state, T + 1)] == ["dream"])
s.release(state, "dream", T + 2)
expect("the one that snoozed is asked again when its time is up", run(state, T + 60) == [] and [w for w, _ in run(state, T + 121)] == ["lm"])
expect("and cannot snooze the same turn twice", "already" in refused(lambda: s.snooze(state, "lm", 60, T + 122)))
state = desk("lm", "dream", "sm")
run(state, T)
s.down(state, "lm", 1)
expect("moving down lets one agent go first", [e["who"] for e in state["queue"]] == ["dream", "lm", "sm"])
state = desk("lm", "dream")
run(state, T)
told = run(state, T + 300)
expect("an offer nobody answers goes to the next, and the silent one goes last", [w for w, _ in told] == ["lm", "dream"] and [e["who"] for e in state["queue"]] == ["dream", "lm"])
expect("a turn is thirty minutes at most", "at most" in refused(lambda: s.ask(desk(), "lm", 1, 1801, "x", T)))

# One whole turn through the command itself.
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, "eyes"), "w") as f:
    f.write("#!/bin/bash\necho open\nwhile sleep 0.3; do [ -f %s/typing ] && echo act; done\n" % tmp)
with open(os.path.join(tmp, "claude-ipc"), "w") as f:
    f.write('#!/bin/bash\n[ "$1" = peers ] && echo \'{"peers": [{"alias": "one", "sessionId": "s1", "pid": %d}, {"alias": "two", "sessionId": "s2", "pid": %d}]}\' || echo "$@" >> %s/told\n' % (os.getpid(), os.getpid(), tmp))
with open(os.path.join(tmp, "ioreg"), "w") as f:
    f.write('#!/bin/bash\necho \'"HIDIdleTime" = 900000000000\'\n')
with open(os.path.join(tmp, "pmset"), "w") as f:
    f.write("#!/bin/bash\n")
for name in ("eyes", "claude-ipc", "ioreg", "pmset"):
    os.chmod(os.path.join(tmp, name), 0o755)


def cli(who, *words):
    env = {**os.environ, "S4S_STATE": os.path.join(tmp, "state"), "S4S_EYES": os.path.join(tmp, "eyes"),
           "PATH": tmp + ":" + os.environ["PATH"], "CLAUDE_CODE_SESSION_ID": {"one": "s1", "two": "s2"}[who]}
    p = subprocess.run([sys.executable, os.path.join(HERE, "s4s"), *words], capture_output=True, text=True, env=env, timeout=30)
    return p.returncode, p.stdout + p.stderr


try:
    code, out = cli("one", "ask", "--for", "10m", "--why", "first")
    expect("with the owner away the first to ask has it at once", code == 0 and "Yours until" in out)
    code, out = cli("two", "ask", "--for", "10m", "--why", "second")
    expect("the second is queued and told who has it", code == 0 and "Queued, number 1: one has it" in out)
    begun = time.time()
    ok = cli("one", "holds")[0] == 0
    expect("the holder may go on, quickly enough to ask before every key", ok and time.time() - begun < 0.5)
    expect("the other may not", cli("two", "holds")[0] == 1)
    cli("one", "release")
    code, out = cli("two", "wait")
    expect("released, it goes to the one waiting", code == 0 and "Yours until" in out and cli("two", "holds")[0] == 0)
    open(os.path.join(tmp, "typing"), "w").close()
    time.sleep(8)
    code, out = cli("two", "holds")
    expect("the owner typing for a few seconds takes it away", code == 1 and "owner is back" in out)
    with open(os.path.join(tmp, "told")) as f:
        expect("and the holder is sent a message saying so", "--to two" in f.read())
finally:
    with open(os.path.join(tmp, "state", "state.json")) as f:
        os.kill(json.load(f)["watch"]["pid"], 15)
finish()

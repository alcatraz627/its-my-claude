#!/usr/bin/env python3
"""The screen note, on a made-up turn list: loud when another agent has or waits for the desk, once a session when
nobody does, silent for the holder and for what disturbs nobody. Runs the real hook."""
import json
import os
import subprocess
import sys
import tempfile
import time

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard-s4s-turn.py")
fails = 0


def ok(name, good, got=""):
    global fails
    fails += not good
    print(("ok    " if good else "FAIL  ") + name + ("" if good else "  got: %r" % (got,)))


def desk(slots=(), queue=()):
    """A fresh folder with these turns: (who, session, needs)."""
    d = tempfile.mkdtemp()
    now = time.time()
    with open(os.path.join(d, "state.json"), "w") as f:
        json.dump({"slots": [{"who": w, "sid": s, "needs": n.split(","), "end": now + 600} for w, s, n in slots],
                   "queue": [{"who": w, "sid": s, "needs": n.split(",")} for w, s, n in queue]}, f)
    return d


def says(d, cmd, sid="me"):
    env = {**os.environ, "S4S_STATE": d, "WARN_LOG_STORE": os.path.join(d, "warn.jsonl")}
    p = subprocess.run([sys.executable, HOOK], input=json.dumps({"tool_name": "Bash", "session_id": sid, "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, env=env)
    if p.returncode or p.stderr:
        return "broke: " + p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else ""


PRESS = ["cliclick c:1,2", "bash ~/.claude/scripts/desktop.sh click 1 2", "osascript -e 'tell app \"Finder\" to activate'"]
SHOW = ["open -a Safari x.html", "screencapture -x a.png", "sleep 1; /usr/sbin/screencapture a.png"]
QUIET = ["screencapture -x -l 42 a.png", "screencapture -xl42 a.png", "open -g x.html", "bash ~/.claude/scripts/desktop.sh windows", "osascript -e 'volume 3'",
         "echo 'open the door'", "rg cliclick .", "s4s run --for 1m --why x -- cliclick c:1,2"]

other = desk(slots=[("lm", "them", "screen")])
got = {c: says(other, c) for c in PRESS + SHOW}
ok("another agent has the screen: every use is noted, with who", all("lm has the screen until" in v for v in got.values()), got)
ok("and noted again the next time", "lm has the screen" in says(other, SHOW[0]))
got = {c: says(other, c) for c in QUIET}
ok("what disturbs nobody, or is only a mention, is not", not any(got.values()), got)
d = desk(slots=[("me", "me", "heavy"), ("lm", "them", "screen")])
ok("asking s4s holds first does not quiet it for an agent with only a build", "lm has the screen" in says(d, "s4s holds && cliclick c:1,2"))
d = desk(slots=[("lm", "them", "mic")])
ok("a turn on the microphone is not the screen", says(d, SHOW[0]) == "")
d = desk(queue=[("sb", "them", "apps")])
ok("somebody waiting for it: the note names them", "sb is next" in says(d, SHOW[1]))

d = desk()
ok("nobody has it: opening a page or taking a picture says nothing", not any(says(d, c) for c in SHOW))
ok("the first press gets the command", 's4s ask --for 5m' in says(d, PRESS[0]))
ok("the second gets nothing", says(d, PRESS[1]) == "")
ok("another session gets its own", "Nobody has the screen" in says(d, PRESS[0], "two"))

d = desk(slots=[("me", "me", "screen"), ("lm", "them", "mic")])
ok("the holder hears nothing", not any(says(d, c) for c in PRESS + SHOW))
os.makedirs(os.path.join(d, "told"))
with open(os.path.join(d, "told", "me"), "w") as f:
    json.dump({"once": True, "open": True}, f)
says(d, PRESS[0])
says(d, PRESS[0])
with open(os.path.join(d, "warn.jsonl")) as f:
    rows = [json.loads(x) for x in f]
ok("a turn taken after a note is counted as followed, once", [r.get("kind") for r in rows] == ["heed"], rows)

d = desk()
with open(os.path.join(d, "state.json"), "w") as f:
    f.write("{broken")
ok("a state that cannot be read breaks nothing", "broke" not in says(d, SHOW[0]))
print("\n%d failed" % fails)
sys.exit(bool(fails))

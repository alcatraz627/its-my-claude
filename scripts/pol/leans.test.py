#!/usr/bin/env python3
"""Checks the owner's leans: what agents hear, when they hear it, and who may change the list.

Runs the real command on a scratch list, never the owner's. Usage: python3 leans.test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LEANS = os.environ.get("LEANS", os.path.join(HERE, "leans.py"))
T = tempfile.mkdtemp(prefix="leans-test-")
LIMITS = os.path.join(T, "limits.json")
CODEX = os.path.join(T, "codex.json")
fails = []


def ok(name, cond, detail=""):
    print("%s  %s%s" % ("pass" if cond else "FAIL", name, "" if cond else "  " + repr(detail)[:400]))
    if not cond:
        fails.append(name)


def run(*argv, stdin="", real=False, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("POL_ROOT", "LEANS_STATE")}
    e.update(POLICY_LIMITS=LIMITS, POLICY_CODEX=CODEX, LEANS_STATE=os.path.join(T, "heard"))
    if not real:
        e["POL_ROOT"] = os.path.join(T, "policy")
    e.update(env)
    r = subprocess.run([sys.executable, LEANS, *argv], input=stdin, capture_output=True, text=True, env=e)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def week(pct, codex=10):
    with open(LIMITS, "w") as f:
        json.dump({"week": {"pct": pct}, "5h": {"pct": 5}, "resets_at": int(time.time()) + 9000}, f)
    with open(CODEX, "w") as f:
        json.dump({"rateLimits": {"secondary": {"usedPercent": codex}}}, f)


def start(sid):
    out = run("hook-start", stdin=json.dumps({"session_id": sid}))[1]
    return json.loads(out)["additionalContext"] if out else ""


def prompt(sid, **env):
    return run("hook-prompt", stdin="hello", CLAUDE_HINT_SID=sid, **env)[1]


week(50)
ok("with no leans, a session hears nothing at its start or after", (start("a"), prompt("a")) == ("", ""), start("a"))

run("add", "Handing over work", "less", "Do the main work yourself.")
run("add", "Gemini Neon", "usual", "Try it.")
said = start("a")
ok("a lean is heard in the owner's own words", 'Less: Handing over work ("Do the main work yourself.").' in said, said)
ok("a row set to usual is left out", "Neon" not in said, said)
ok("agents are told to decide, and that it is not a target", "decide yourself" in said and "not a target" in said, said)
ok("a session that has heard it is not told again", prompt("a") == "", prompt("a"))
first = prompt("b")
ok("a session already running when the first lean was written hears it on its next message", "Less: Handing over work" in first and "(changed)" not in first, first)

run("set", "gemini-neon", "--way", "more")
again = prompt("a")
ok("a change is heard once by a running session, and says it changed", "(changed)" in again and "More: Gemini Neon" in again and prompt("a") == "", again)
ok("after a compaction the session hears the list again", "More: Gemini Neon" in start("a"), "")

run("add", "Fable", "less", "Say what it buys.", "--while", "week:80")
ok("a lean tied to a meter is quiet below its number", "Fable" not in run("say")[1], run("say"))
week(80)
ok("and at the number itself", "Fable" not in run("say")[1], run("say"))
week(81)
crossed = prompt("a")
ok("crossing the number is heard as a change", "Fable (while the weekly meter is above 80%" in crossed, crossed)
os.utime(LIMITS, (time.time() - 4000, time.time() - 4000))
ok("an old reading does not count as above it", "Fable" not in run("say")[1], run("say"))
ok("a meter that goes quiet is not announced as a change", prompt("a") == "", prompt("a"))
week(50, codex=91)
run("add", "Astra", "less", "--while", "codex:90")
ok("the Codex meter works the same way", "Astra (while the Codex weekly meter is above 90%)" in run("say")[1], run("say"))

run("set", "handing-over-work", "--for", "2h")
ok("a lean for a while applies until its time", "Handing over work" in run("say")[1], run("say"))
later = str(int(time.time()) + 3 * 3600)
ok("and stops by itself after it", "Handing over work" not in run("say", POL_NOW=later)[1], run("say", POL_NOW=later))

for i in ("handing-over-work", "gemini-neon", "fable", "astra"):
    run("remove", i)
gone = prompt("a")
ok("removing the last lean tells a session that heard them, once", "no longer apply" in gone and prompt("a") == "", gone)
ok("a session that never heard one is told nothing", prompt("c") == "", prompt("c"))

ok("a second lean about the same thing is refused", run("add", "Sol", "more")[0] == 0 and run("add", "sol", "less")[0] == 2)
for name, argv in {"an unknown direction": ("add", "X", "lots"), "a meter with no number": ("add", "X", "less", "--while", "week"),
                   "two conditions at once": ("add", "X", "less", "--while", "week:80", "--for", "2h"),
                   "a row that is not there": ("set", "nope", "--way", "less"), "a very long sentence": ("add", "X", "less", "w" * 300)}.items():
    code, _, err = run(*argv)
    ok("%s is refused and says why" % name, code == 2 and err.startswith("leans: "), (code, err))
ok("refusals changed nothing", [r["id"] for r in json.loads(run("json")[1])["leans"]] == ["sol"], run("json"))

store = os.path.join(T, "policy", "leans.json")
run("set", "sol", "--words", 'Line one\n"quoted" \\n and {"json": 1}')
heard = run("say")[1]
ok("quotes, line breaks and slashes stay one plain line", "\n" not in heard and "\\" not in heard and '"quoted"' in heard, heard)
with open(store, "w") as f:
    f.write("{half a file")
ok("a broken list says nothing and breaks nothing", run("hook-prompt", stdin="x", CLAUDE_HINT_SID="d")[:2] == (0, ""), run("say"))
ok("and is not overwritten by a change", run("add", "Y", "more")[0] == 2 and open(store).read() == "{half a file", open(store).read())

real = os.path.expanduser("~/.claude/policy/leans.json")
before = os.path.exists(real) and open(real).read()
code, _, err = run("add", "From an agent", "more", real=True, CLAUDECODE="1")
ok("an agent cannot change the owner's own list", code == 2 and "owner" in err and before == (os.path.exists(real) and open(real).read()), (code, err))

subprocess.run(["trash", T], capture_output=True)
print("\n%d failed" % len(fails))
sys.exit(1 if fails else 0)

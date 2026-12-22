#!/usr/bin/env python3
"""Checks the leftovers list on a scratch store. Usage: python3 leftovers.test.py"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.realpath(tempfile.mkdtemp(prefix="leftovers-test-"))
os.environ["LEFTOVERS_STORE"] = os.path.join(T, "list.json")
sys.path.insert(0, HERE)
import leftovers  # noqa: E402

fails = []


def ok(name, cond, detail=""):
    print("%s  %s%s" % ("pass" if cond else "FAIL", name, "" if cond else "  " + repr(detail)[:300]))
    if not cond:
        fails.append(name)


def run(*argv, **env):
    r = subprocess.run([sys.executable, os.path.join(HERE, "leftovers.py"), *argv], capture_output=True, text=True, env={**os.environ, **env})
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def due(cwd, days):
    os.environ["POL_NOW"] = str(time.time() + days * 86400)
    try:
        return leftovers.due(cwd)
    finally:
        del os.environ["POL_NOW"]


proj, other, big, copy = (os.path.join(T, n) for n in ("proj", "proj-two", "bundles", "copy"))
for d in (os.path.join(proj, "sub"), other, big, copy):
    os.makedirs(d)

ok("a path that is not there is refused", run("add", T + "/nope", "--what", "x")[0] == 2)
ok("it asks what the thing is", "say what it is" in run("add", big)[2])
run("add", big, "--what", "docs bundles", "--for", "60d", "--project", proj, "--agent", "docs")
run("add", copy, "--what", "working copy", "--for", "10d", "--project", proj)
ok("before the date nobody is asked", due(proj, 5) == [])
ok("one passing its date does not bring up the other", [m.split("@")[0] for m, _ in due(proj, 11)] == [copy], due(proj, 11))
words = dict((m.split("@")[0], w) for m, w in due(os.path.join(proj, "sub"), 61))
ok("a session in a folder inside the project is asked, with who made it", "docs bundles, made by docs" in words.get(big, ""), words)
ok("a project whose name only starts the same is not asked", due(other, 61) == [], due(other, 61))
before = due(proj, 61)[0][0]
run("keep", big, "--for", "300d")
ok("keeping it moves the date", all(big not in m for m, _ in due(proj, 61)) and due(proj, 301))
ok("a moved date asks again later, as a new question", before not in [m for m, _ in due(proj, 301)])
os.rmdir(copy)
ok("a thing already gone is not asked about", all(copy not in m for m, _ in due(proj, 61)))
run("done", big)
ok("done takes it off the list, and the gone one went with it", run("list")[1] == "Nothing on the list.", run("list"))

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

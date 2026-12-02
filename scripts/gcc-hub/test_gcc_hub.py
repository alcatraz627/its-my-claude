#!/usr/bin/env python3
"""Drives gcc-hub as a subprocess against a throwaway HOME and a stand-in launchctl,
so switching startup entries on and off never touches the real launchd.

Run: /usr/bin/python3 ~/.claude/scripts/gcc-hub/test_gcc_hub.py
"""
import json
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile

HUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gcc-hub")
PY = "/usr/bin/python3"
results = []


def expect(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not detail else "\n     got: " + str(detail)))


T = tempfile.mkdtemp(prefix="gcc-hub-test-")
HOME = os.path.join(T, "home")
BIN = os.path.join(T, "bin")
LOG = os.path.join(T, "launchctl.log")
os.makedirs(os.path.join(HOME, "Library", "LaunchAgents"))
os.makedirs(os.path.join(HOME, ".claude", "scheduled"))
os.makedirs(BIN)
with open(os.path.join(HOME, "Library", "LaunchAgents", "com.alcatraz.testsvc.plist"), "wb") as f:
    plistlib.dump({"Label": "com.alcatraz.testsvc", "ProgramArguments": [os.path.join(HOME, ".claude", "gcc-testsvc")],
                   "KeepAlive": True}, f)
with open(os.path.join(HOME, ".claude", "scheduled", "registry.json"), "w") as f:
    json.dump({}, f)
stub = os.path.join(BIN, "launchctl")
with open(stub, "w") as f:
    # list shows the entry until a bootout has been asked for, unless STUB_STUCK is set (a bootout that does not take)
    f.write('#!/bin/sh\necho "$@" >> "%s"\n'
            '[ "$1" = bootout ] && touch "%s.gone"\n'
            'case "$1" in list) printf "PID\\tStatus\\tLabel\\n"; '
            '{ [ -e "%s.gone" ] && [ -z "$STUB_STUCK" ]; } || printf -- "-\\t0\\tcom.alcatraz.testsvc\\n";; esac\n' % (LOG, LOG, LOG))
os.chmod(stub, os.stat(stub).st_mode | stat.S_IXUSR)
META = os.path.join(HOME, ".claude", "scheduled", "agents-meta.json")


def run(*args, stuck=False):
    env = {**os.environ, "HOME": HOME, "PATH": BIN + ":/usr/bin:/bin"}
    if stuck:
        env["STUB_STUCK"] = "1"
    env.pop("NO_COLOR", None)
    return subprocess.run([PY, HUB, *args], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)


def calls():
    """The launchctl calls that change something (list and print-disabled only read)."""
    try:
        lines = open(LOG).read().splitlines()
    except OSError:
        return ""
    return "\n".join(x for x in lines if x.split(" ")[0] in ("bootout", "bootstrap", "enable", "disable"))


try:
    r = run("agents", "--json")
    rows = json.loads(r.stdout)
    expect("agents --json lists the entry", r.returncode == 0 and [x["name"] for x in rows] == ["gcc-testsvc"], r.stdout + r.stderr)
    r = run("agents", "--plain")
    expect("agents --plain is accepted and has no escapes", r.returncode == 0 and "\033[" not in r.stdout, r.stderr)

    # a stray option is a usage error, not ignored
    for args in (("agents", "list", "--zz"), ("agents", "show", "gcc-testsvc", "--zz"), ("agents", "off", "gcc-testsvc", "--zz"),
                 ("tools", "--zz")):
        r = run(*args)
        expect("%s: exit 2" % " ".join(args), r.returncode == 2 and "unknown option" in r.stderr, r.stderr)
    r = run("agents", "-h")
    expect("agents -h prints its usage, exit 0", r.returncode == 0 and "USAGE" in r.stdout and "gcc agents off" in r.stdout, r.stderr)

    # switching off asks, can be rehearsed, and runs only when told
    r = run("agents", "off", "gcc-testsvc")
    expect("off with no terminal and no -y is refused (exit 1), nothing unloaded",
           r.returncode == 1 and calls() == "", r.stderr + calls())
    r = run("agents", "off", "gcc-testsvc", "--dry-run")
    expect("off --dry-run says what would change and changes nothing",
           r.returncode == 0 and "would switch off" in r.stdout and calls() == "", r.stdout + r.stderr)
    r = run("agents", "on", "gcc-testsvc", "--dry-run")
    expect("on --dry-run changes nothing", r.returncode == 0 and calls() == "", r.stdout + r.stderr)
    r = run("agents", "off", "gcc-testsvc", "-y", stuck=True)
    expect("off that did not unload says so (exit 1) and does not print 'off:'",
           r.returncode == 1 and "could not unload" in r.stderr and "off:" not in r.stdout, r.stdout + r.stderr)
    r = run("agents", "off", "gcc-testsvc", "-y")
    expect("off -y unloads and disables (the refusals above were not just a broken off)",
           r.returncode == 0 and "off: gcc-testsvc" in r.stdout and "bootout" in calls() and "disable gui" in calls(), r.stdout + r.stderr + calls())

    # notes: a damaged file is never read as empty and written over
    with open(META, "w") as f:
        json.dump({"com.alcatraz.other": {"note": "keep me"}}, f)
    r = run("agents", "note", "gcc-testsvc", "hello")
    kept = json.load(open(META))
    expect("note keeps the other entries' notes", r.returncode == 0 and kept["com.alcatraz.other"]["note"] == "keep me"
           and kept["com.alcatraz.testsvc"]["note"] == "hello", r.stderr)
    with open(META, "w") as f:
        f.write('{"com.alcatraz.other": {"note": "keep')
    before = open(META).read()
    r = run("agents", "note", "gcc-testsvc", "new")
    expect("note on a damaged notes file refuses (exit 1), names the file, leaves it untouched",
           r.returncode == 1 and "agents-meta.json" in r.stderr and open(META).read() == before, r.stderr)
finally:
    shutil.rmtree(T, ignore_errors=True)

print("\n%d/%d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)

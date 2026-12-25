#!/usr/bin/env python3
"""Checks that svc pi reaches the Pi by its tailnet name first and by csync's ssh when that fails.

Uses stand-in ssh and tailscale commands; it does not model the Pi itself.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "svc-pi.py")
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + detail))
    if not cond:
        fails.append(name)


root = tempfile.mkdtemp(prefix="svc-pi-test-")
log = os.path.join(root, "ssh.log")


def stub(name, body):
    p = os.path.join(root, name)
    with open(p, "w") as f:
        f.write("#!/bin/bash\n" + body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


# The stand-in ssh records its arguments, and refuses to connect to any target named in FAIL.
SSH = stub("ssh", 'echo "$*" >> "%s"\nfor t in $HANG; do case " $* " in *" $t "*) exec sleep 5;; esac; done\nfor t in $FAIL; do case " $* " in *" $t "*) echo "connect refused $t" >&2; exit 255;; esac; done\necho "ran on pi"\n' % log)
TS = stub("tailscale", 'if [ -n "$TS_DOWN" ]; then echo "Tailscale is stopped." >&2; exit 1; fi\ncat "%s"\n' % os.path.join(root, "status.json"))


def status(online=True):
    with open(os.path.join(root, "status.json"), "w") as f:
        json.dump({"Peer": {"k": {"HostName": "raspberrypi", "DNSName": "raspberrypi.tail-x.ts.net.", "Online": online}}}, f)


def run(args, **env):
    if os.path.exists(log):
        os.remove(log)
    e = dict(os.environ, SVC_PI_SSH=SSH, SVC_PI_TAILSCALE=TS, SVC_PI_CSYNC_CONFIG=os.path.join(root, "cfg"), **env)
    r = subprocess.run([sys.executable, SCRIPT] + args, capture_output=True, text=True, env=e, timeout=30)
    calls = open(log).read().splitlines() if os.path.exists(log) else []
    return r, calls


status(True)
r, calls = run(["route"])
check("the tailnet name is tried first and used when it connects",
      r.returncode == 0 and "tailnet" in r.stdout and len(calls) == 1 and " raspberrypi " in " %s " % calls[0], r.stdout + str(calls))

r, calls = run(["route"], TS_DOWN="1")
check("with tailscale stopped it goes by csync's ssh", r.returncode == 0 and "csync ssh" in r.stdout
      and len(calls) == 1 and "csync-rpi" in calls[0], r.stdout + r.stderr + str(calls))

status(False)
r, calls = run(["route"])
check("a Pi offline on the tailnet goes by csync's ssh", r.returncode == 0 and "csync ssh" in r.stdout, r.stdout + r.stderr)

status(True)
r, calls = run(["route"], FAIL="raspberrypi")
check("a tailnet ssh that cannot connect falls back to csync's ssh",
      r.returncode == 0 and "csync ssh" in r.stdout and len(calls) == 2, r.stdout + r.stderr + str(calls))

r, calls = run(["route"], FAIL="raspberrypi csync-rpi")
check("with both routes down it stops and names both", r.returncode == 3 and "tailnet" in r.stderr
      and "csync ssh" in r.stderr, r.stderr)

with open(os.path.join(root, "status.json"), "w") as f:
    json.dump({"BackendState": "Stopped", "Peer": {}}, f)
r, calls = run(["route"], FAIL="csync-rpi")
check("a stopped tailscale is named as stopped, not as a missing device",
      r.returncode == 3 and "tailscale is stopped" in r.stderr, r.stderr)
status(True)

r, calls = run(["route"], HANG="raspberrypi", SVC_PI_LIMIT="1")
check("a tailnet that waits for a sign-in falls back to csync's ssh", r.returncode == 0 and "csync ssh" in r.stdout, r.stdout + r.stderr)

r, calls = run(["up", "caddy"])
check("up starts it with the Pi's own command, never PM2", r.returncode == 0 and calls
      and calls[-1].endswith('pi-ctl" start caddy') and "pm2" not in calls[-1], str(calls))

r, _ = run(["up"])
check("a verb that needs a name refuses without one", r.returncode == 2, r.stderr)

print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)

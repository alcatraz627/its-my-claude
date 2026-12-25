#!/usr/bin/env python3
"""A real pm2 in a folder of its own: a restored service that always fails must not spin."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CALM = os.path.join(HERE, "pm2-calm.py")
PM2 = "/opt/homebrew/bin/pm2"
failed = 0


def check(what, ok, seen=""):
    global failed
    failed += not ok
    print(("PASS " if ok else "FAIL ") + what + (f"  ({seen})" if seen != "" else ""))


# A short path: pm2's socket lives in it, and a socket's path has a length limit.
home = tempfile.mkdtemp(prefix="calm", dir="/tmp")
env = {"HOME": os.environ["HOME"], "PATH": "/opt/homebrew/bin:/usr/bin:/bin", "PM2_HOME": home, "SVC_DIR": home}


def pm2(*args):
    return subprocess.run([PM2, *args], env=env, capture_output=True, text=True, timeout=60).stdout


def calm(verb):
    return subprocess.run([sys.executable, CALM, verb], env=env, capture_output=True, text=True, timeout=120).stdout


def restarts():
    out = pm2("jlist", "--silent")
    return json.loads(out[out.index("["):])[0]["pm2_env"]["restart_time"]


def restore_aged():
    """What a login does: the saved list comes back with a service created long ago."""
    pm2("kill")
    with open(f"{home}/dump.pm2") as f:
        apps = json.load(f)
    apps[0]["created_at"] = 1700000000000
    with open(f"{home}/dump.pm2", "w") as f:
        json.dump(apps, f)


try:
    pm2("start", "/usr/bin/true", "--name", "broken", "--interpreter", "none")
    pm2("save", "--force")

    restore_aged()
    pm2("resurrect")
    time.sleep(3)
    spun = restarts()
    check("without the wait, pm2 does not stop the loop", spun > 40, spun)

    calm("watch")
    time.sleep(2)
    said = calm("watch")
    check("a running loop is found and slowed", "now waits" in said, said.strip())
    a = restarts()
    time.sleep(4)
    b = restarts()
    check("and stays slow", b - a <= 4, b - a)

    restore_aged()
    said = calm("saved")
    check("a saved service with no wait is given one", "broken" in said, said.strip())
    check("the saved list stays private", oct(os.stat(f"{home}/dump.pm2").st_mode & 0o777) == "0o600")
    pm2("resurrect")
    time.sleep(4)
    slow = restarts()
    check("restored with the wait, it does not spin", slow <= 4, slow)
    check("a second pass changes nothing", "already waits" in calm("saved"))
finally:
    pm2("kill")
    shutil.rmtree(home, ignore_errors=True)

print("ALL PASS" if not failed else f"{failed} FAILED")
sys.exit(1 if failed else 0)

#!/usr/bin/env python3
"""Keeps a broken pm2 service from restarting hundreds of times a second.

pm2 gives up on a crash loop only during a service's first 16 seconds, counted
from the day it was created. A service restored at login keeps its old date, so
that check never applies to it. With a growing wait between tries (1 s up to
15 s) a broken service costs next to nothing and still recovers by itself.

  pm2-calm.py saved   give every saved service that wait (pm2-restore, at login)
  pm2-calm.py watch   find a running service in a loop and give it that wait (gcc-svc)
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

WAIT_MS = 1000
LOOP = 20  # restarts between two passes, which are five minutes apart
PM2 = os.environ.get("PM2_BIN", "/opt/homebrew/bin/pm2")
PM2_HOME = os.environ.get("PM2_HOME") or os.path.expanduser("~/.pm2")
STATE_DIR = os.environ.get("SVC_DIR") or os.path.expanduser("~/.claude/dev-servers")


def waits(env):
    return bool(env.get("restart_delay") or env.get("exp_backoff_restart_delay"))


def write_private(path, text):
    """Replace a file in one step. The saved list holds environments, so only its owner may read it."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def saved():
    changed = []
    for name in ("dump.pm2", "dump.pm2.bak"):
        path = os.path.join(PM2_HOME, name)
        try:
            with open(path) as f:
                apps = json.load(f)
        except (OSError, ValueError):
            continue
        bare = [a for a in apps if not waits(a)]
        for a in bare:
            a["exp_backoff_restart_delay"] = WAIT_MS
        if bare:
            write_private(path, json.dumps(apps))
            changed += [a.get("name") for a in bare]
    return sorted(set(changed))


def loops(before, apps):
    """Services with no wait that restarted many times since the last pass."""
    found = []
    for a in apps:
        env, name = a.get("pm2_env") or {}, a.get("name")
        now, then = env.get("restart_time") or 0, before.get(name)
        if then is not None and now - then >= LOOP and not waits(env) and env.get("autorestart", True):
            found.append((name, now - then))
    return found


def watch():
    out = subprocess.run([PM2, "jlist", "--silent"], capture_output=True, text=True, timeout=120).stdout
    apps = json.loads(out[out.index("["):])
    path = os.path.join(STATE_DIR, "pm2-restarts.json")
    try:
        with open(path) as f:
            before = json.load(f)
    except (OSError, ValueError):
        before = {}
    for name, count in loops(before, apps):
        done = subprocess.run([PM2, "restart", name, f"--exp-backoff-restart-delay={WAIT_MS}"],
                              capture_output=True, timeout=120).returncode == 0
        print(f"pm2-calm: {name} restarted {count} times since the last pass; "
              + ("it now waits between tries" if done else "could not slow it down"))
        with open(os.path.join(STATE_DIR, "svc-events.jsonl"), "a") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "event": "crashloop", "name": name, "restarts": count, "slowed": done}) + "\n")
    write_private(path, json.dumps({a["name"]: (a.get("pm2_env") or {}).get("restart_time") or 0 for a in apps}))


if __name__ == "__main__":
    verb = sys.argv[1] if len(sys.argv) == 2 else ""
    if verb == "saved":
        names = saved()
        print("pm2-calm: " + (", ".join(names) if names else "every saved service already waits"))
    elif verb == "watch":
        watch()
    else:
        print(__doc__)
        sys.exit(0 if verb in ("-h", "--help") else 2)

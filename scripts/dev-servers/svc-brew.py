#!/usr/bin/env python3
"""Databases and brokers that run as Homebrew services (redis, postgres), started when an agent needs one and
stopped once nothing has used it for a while.

An agent runs `svc need redis` before it uses redis. If redis is down it comes up, and from then on every
session shares the same copy. Any open connection counts as use, an agent's included, because a database
nobody is connected to is idle whoever left it. Past the limit (svc.brew_idle_hours, 12 by default) the next
reap stops it, unless a hold (`svc hold redis 2d <why>`) says to keep it up. Stopping loses nothing: the data
stays on disk and `svc need` brings it back.

    svc-brew.py need <name>        start if down, wait for its port, mark it used
    svc-brew.py down <name>        stop now
    svc-brew.py watch              note which ones have a connection now
    svc-brew.py reap [--dry-run]   stop the ones unused past their limit
    svc-brew.py status [--json]    each one: running, connections, time unused, limit, hold
    svc-brew.py names              the services it looks after, one per line

Only the services listed in svc-brew.json are touched (defaults: redis on 6379, postgresql@17 on 5432).
Tests: svc-brew.test.py
"""
import json
import os
import subprocess
import sys
import time

DIR = os.environ.get("SVC_DIR", os.path.join(os.path.expanduser("~"), ".claude", "dev-servers"))
CONFIG = os.path.join(DIR, "svc-brew.json")
STATE = os.path.join(DIR, "svc-brew-state.json")
HOLDS = os.path.join(DIR, "svc-holds.json")
EVENTS = os.path.join(DIR, "svc-events.jsonl")
POL = os.path.join(os.path.expanduser("~"), ".claude", "scripts", "pol", "pol.sh")
BREW = os.environ.get("SVC_BREW_BIN", "/opt/homebrew/bin/brew")
SESSION = os.environ.get("CLAUDE_CODE_SESSION_ID", "manual")
DEFAULTS = {"redis": {"port": 6379}, "postgresql@17": {"port": 5432}}
START_WAIT_S = 30


def load(path, default):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def services():
    return load(CONFIG, None) or DEFAULTS


def now():
    return time.time()


def limit_hours():
    """The owner's limit from the policy store, 12 hours when it cannot be read."""
    try:
        r = subprocess.run(["bash", POL, "get", "svc.brew_idle_hours"], capture_output=True, text=True, timeout=10)
        return float(r.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return 12.0


def listening(port):
    r = subprocess.run(["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:LISTEN"], capture_output=True, text=True)
    return r.returncode == 0 and bool(r.stdout.strip())


def connections(port):
    """Open client connections to the port. Each local connection shows twice in lsof, once per end; only the
    server's end has the port on the left."""
    r = subprocess.run(["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:ESTABLISHED"], capture_output=True, text=True)
    return sum(1 for line in r.stdout.splitlines()[1:] if (":%d->" % port) in line)


def brew(action, name):
    r = subprocess.run([BREW, "services", action, name], capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def by_hand(name):
    """Stop a postgres that something started with pg_ctl. brew has no record of that copy, so its own stop does nothing to it."""
    root = os.path.dirname(os.path.dirname(BREW))
    ctl, data = os.path.join(root, "opt", name, "bin", "pg_ctl"), os.path.join(root, "var", name)
    if name.startswith("postgresql") and os.path.exists(ctl):
        subprocess.run([ctl, "-D", data, "stop", "-m", "fast"], capture_output=True, text=True, timeout=60)


def stop(name):
    """Stop it however it was started. Says so only once nothing listens on its port."""
    port = services()[name]["port"]
    ok, why = brew("stop", name)
    if listening(port):
        by_hand(name)
    for _ in range(10):
        if not listening(port):
            stopped(name)
            return True, ""
        time.sleep(1)
    return False, why if not ok else "something still listens on %d" % port


def emit(event, name, **kw):
    with open(EVENTS, "a") as fh:
        fh.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), event=event, name=name,
                                 kind="brew", session=SESSION, **kw)) + "\n")


def held(name, at):
    h = load(HOLDS, {}).get(name)
    return h if h and (h.get("until") or 0) > at else None


def mark(state, name, at, started=False):
    row = state.setdefault(name, {})
    row["last_used"] = at
    row["up"] = True
    if started:
        row["started"] = at


def stopped(name):
    """Remember that svc stopped it, so the next time it is seen running counts as a fresh start."""
    state = load(STATE, {})
    state.setdefault(name, {})["up"] = False
    save(STATE, state)


def need(name):
    svc = services().get(name)
    if not svc:
        return "svc: %s is not a service svc starts on demand (known: %s)" % (name, ", ".join(sorted(services())))
    state = load(STATE, {})
    if listening(svc["port"]):
        mark(state, name, now())
        save(STATE, state)
        print("%s already up on %d" % (name, svc["port"]))
        return None
    ok, why = brew("start", name)
    if not ok:
        return "svc: brew could not start %s: %s" % (name, why)
    emit("need", name, port=svc["port"])
    for _ in range(START_WAIT_S):
        if listening(svc["port"]):
            mark(state, name, now(), started=True)
            save(STATE, state)
            print("%s up on %d (stops after %g h unused; keep it: svc hold %s 2d <why>)" % (name, svc["port"], limit_hours(), name))
            return None
        time.sleep(1)
    return "svc: %s started but nothing listens on %d after %ds" % (name, svc["port"], START_WAIT_S)


def down(name):
    if name not in services():
        return "svc: %s is not a brew service svc looks after" % name
    ok, why = stop(name)
    if not ok:
        return "svc: could not stop %s: %s" % (name, why)
    emit("down", name, revive="svc need " + name)
    print("stopped %s: revive: svc need %s" % (name, name))
    return None


def watch():
    """Note what is in use now. A service seen coming up since the last look counts as just started, however it
    was started (Switchboard's Start button, brew, a login item), so it gets its full limit."""
    state, at = load(STATE, {}), now()
    for name, svc in services().items():
        up = listening(svc["port"])
        row = state.setdefault(name, {})
        if up and (not row.get("up") or connections(svc["port"]) > 0):
            mark(state, name, at, started=not row.get("up"))
        row["up"] = up
    save(STATE, state)


def rows():
    state, at, hours = load(STATE, {}), now(), limit_hours()
    out = []
    for name, svc in sorted(services().items()):
        up = listening(svc["port"])
        row = state.get(name, {})
        last = max(row.get("last_used") or 0, row.get("started") or 0)
        unused_h = (at - last) / 3600 if up and last else None
        hold = held(name, at)
        verdict = ("stopped" if not up else "held" if hold else
                   "in use" if connections(svc["port"]) > 0 else
                   "REAP" if unused_h is not None and unused_h > hours else "idle")
        out.append({"name": name, "port": svc["port"], "running": up, "connections": connections(svc["port"]) if up else 0,
                    "unused_h": None if unused_h is None else round(unused_h, 1), "limit_h": hours,
                    "hold": hold and {"until": hold["until"], "why": hold.get("why", "")}, "verdict": verdict})
    return out


def reap(dry):
    watch()
    for r in rows():
        if r["verdict"] != "REAP":
            continue
        if dry:
            print("would stop %s (unused %.1fh)" % (r["name"], r["unused_h"]))
            continue
        ok, why = stop(r["name"])
        if ok:
            emit("reap", r["name"], unused_h=r["unused_h"], revive="svc need " + r["name"])
            print("stopped %s (unused %.1fh): revive: svc need %s" % (r["name"], r["unused_h"], r["name"]))
        else:
            print("svc: could not stop %s: %s" % (r["name"], why), file=sys.stderr)


def status(as_json):
    rs = rows()
    if as_json:
        print(json.dumps(rs))
        return
    print("%-16s %-8s %5s %5s %7s %6s  %s" % ("SERVICE", "STATE", "PORT", "CONN", "UNUSED", "LIMIT", "VERDICT"))
    for r in rs:
        unused = "-" if r["unused_h"] is None else "%.1fh" % r["unused_h"]
        note = r["verdict"] + (" until %s: %s" % (time.strftime("%a %H:%M", time.localtime(r["hold"]["until"])), r["hold"]["why"]) if r["hold"] else "")
        print("%-16s %-8s %5d %5d %7s %5gh  %s" % (r["name"], "online" if r["running"] else "stopped", r["port"], r["connections"], unused, r["limit_h"], note))


def main(argv):
    cmd, rest = (argv[0] if argv else ""), argv[1:]
    if cmd in ("need", "down") and rest:
        err = (need if cmd == "need" else down)(rest[0])
        if err:
            print(err, file=sys.stderr)
            return 1
        return 0
    if cmd == "watch":
        watch()
    elif cmd == "reap":
        reap("--dry-run" in rest)
    elif cmd == "status":
        status("--json" in rest)
    elif cmd == "names":
        print("\n".join(sorted(services())))
    else:
        print(__doc__.strip().split("\n\n")[2])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

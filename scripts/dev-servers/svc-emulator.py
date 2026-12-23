#!/usr/bin/env python3
"""Stops an Android emulator that nobody has used for half an hour.

An emulator left running costs about 6 GB and, at times, most of the processor. Use means data going to or from
it over adb, whoever sent it, so a long script counts as much as a typed command. An agent holding the s4s turn
for the emulator, or a hold (`svc hold emulator 2h <why>`, or `emulator-5584` for one of them), keeps it up.
One with a window is left alone: a person may be using it by hand, which adb does not show.

    svc-emulator.py reap [--dry-run]   note what is in use, stop the ones unused past the limit
    svc-emulator.py status [--json]    each one: port, time unused, hold

Each stop writes the command that starts it again to svc-events.jsonl. Tests: svc-emulator.test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
DIR = os.environ.get("SVC_DIR", os.path.join(HOME, ".claude", "dev-servers"))
STATE = os.path.join(DIR, "svc-emulator-state.json")
HOLDS = os.path.join(DIR, "svc-holds.json")
EVENTS = os.path.join(DIR, "svc-events.jsonl")
TURNS = os.path.join(HOME, ".claude", "state", "s4s", "state.json")
LIMIT_S = float(os.environ.get("SVC_EMULATOR_IDLE_MIN", 30)) * 60
GAP_S = 900     # no look for this long means the Mac slept, and sleep is not idle time


def load(path):
    try:
        with open(path) as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def now():
    return time.time()


def said(*command, timeout=30):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def running():
    """The emulators with no window: name, process, and the command that starts each one."""
    out = []
    for line in said("ps", "-axo", "pid=,command=").splitlines():
        m = re.match(r"\s*(\d+)\s+(\S*/)qemu/\S+/qemu-system-\S+\s+(.*)$", line)
        if not m or not ("-headless " in line or "-no-window" in m[3].split()):
            continue
        port = re.search(r"-ports?\s+(\d+)", m[3])
        open_ports = listens(int(m[1]))
        port = int(port[1]) if port else min((p for p in open_ports if 5554 <= p <= 5682 and p % 2 == 0), default=None)
        # Two started with one port: only the first has it, and a stop sent by name would reach that one.
        if port in open_ports:
            out.append({"name": "emulator-%d" % port, "port": port, "pid": int(m[1]), "start": m[2] + "emulator " + m[3].strip(), "sdk": m[2]})
    return out


def listens(pid):
    """The ports a process listens on."""
    return {int(x) for x in re.findall(r":(\d+) \(LISTEN\)", said("lsof", "-nP", "-a", "-p", str(pid), "-iTCP", "-sTCP:LISTEN"))}


def moved(emulator):
    """How much has gone over its adb connection since it was made. 0 with no connection, None when that cannot be read."""
    listing = said("nettop", "-L", "1", "-n", "-x", "-J", "bytes_in,bytes_out", "-p", str(emulator["pid"]))
    if ".%d," % emulator["pid"] not in listing:
        return None
    return sum(int(a) + int(b) for a, b in re.findall(r"[:.]%d<->\S*?[:.]\d+,(\d+),(\d+)," % (emulator["port"] + 1), listing))


def keeps_up(name, at):
    """What says to leave it running, or None."""
    holds = load(HOLDS)
    for key in (name, "emulator"):
        h = holds.get(key) or {}
        if (h.get("until") or 0) > at:
            return "held until %s: %s" % (time.strftime("%a %H:%M", time.localtime(h["until"])), h.get("why", ""))
    who = [x.get("who") for x in load(TURNS).get("slots", []) if "emulator" in x.get("needs", []) and x.get("end", 0) > at]
    return "s4s turn: %s" % who[0] if who else None


def look():
    """Note which ones were used since the last look. Returns a row for each, with the time it has been unused."""
    state, at, rows, new = load(STATE), now(), [], {}
    slept = at - state.get("at", at) if at - state.get("at", at) > GAP_S else 0
    for e in running():
        was, amount = state.get(e["name"], {}), moved(e)
        fresh = was.get("pid") != e["pid"] or amount is None or amount != was.get("moved")
        why = keeps_up(e["name"], at)
        used = at if fresh or why else was["used"] + slept
        new[e["name"]] = {"pid": e["pid"], "moved": amount, "used": used}
        rows.append({**e, "unused_s": round(at - used), "kept": why})
    save(STATE, {**new, "at": at})
    return rows


def stop(e):
    """Shut one down the way its own tools do. True once it is gone."""
    adb = os.path.join(os.path.dirname(e["sdk"].rstrip("/")), "platform-tools", "adb")
    adb = adb if os.path.exists(adb) else shutil.which("adb") or "/opt/homebrew/bin/adb"
    said(adb, "-s", e["name"], "emu", "kill")
    for _ in range(30):
        if not any(x["pid"] == e["pid"] for x in running()):
            return True
        time.sleep(1)
    return False


def reap(dry):
    for e in look():
        if e["kept"] or e["unused_s"] < LIMIT_S:
            continue
        idle = "%dm" % (e["unused_s"] // 60)
        if dry:
            print("would stop %s (unused %s)" % (e["name"], idle))
        elif stop(e):
            with open(EVENTS, "a") as fh:
                fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "reap", "name": e["name"], "kind": "emulator",
                                     "idle_h": round(e["unused_s"] / 3600, 1), "revive": e["start"]}) + "\n")
            print("stopped %s (unused %s): revive: %s" % (e["name"], idle, e["start"]))
        else:
            print("svc: %s did not stop" % e["name"], file=sys.stderr)


def status(as_json):
    rows = [{k: e[k] for k in ("name", "pid", "unused_s", "kept", "start")} for e in look()]
    if as_json:
        print(json.dumps(rows))
    elif not rows:
        print("none")
    for e in [] if as_json else rows:
        print("%-15s unused %-5s %s" % (e["name"], "%dm" % (e["unused_s"] // 60), e["kept"] or ""))


if __name__ == "__main__":
    verb, rest = (sys.argv[1:] or ["status"])[0], sys.argv[2:]
    if verb == "reap":
        reap("--dry-run" in rest)
    elif verb in ("status", "--json"):
        status("--json" in sys.argv)
    else:
        print(__doc__.strip().split("\n\n")[2])
        sys.exit(2)

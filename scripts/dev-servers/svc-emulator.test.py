#!/usr/bin/env python3
"""The emulator stop, on two stand-in emulators and a made-up clock: data over adb counts as use, half an hour
without any stops that one only, and a hold, an s4s turn, a window or the Mac sleeping do not."""
import importlib.util
import json
import os
import sys
import tempfile

d = tempfile.mkdtemp()
os.environ["SVC_DIR"] = d
spec = importlib.util.spec_from_file_location("svc_emulator", os.path.join(os.path.dirname(os.path.realpath(__file__)), "svc-emulator.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.TURNS = os.path.join(d, "turns.json")
fails = 0


def ok(name, good, got=""):
    global fails
    fails += not good
    print(("ok    " if good else "FAIL  ") + name + ("" if good else "  got: %s" % (got,)))


SDK = "/opt/homebrew/share/android-commandlinetools/emulator/"
ARGS = "-avd ui -read-only -no-window -port %d"
world = {"clock": 1_000_000.0, "up": {1: 5584, 2: 5586}, "bytes": {1: 100, 2: 100}, "window": False, "portless": set()}


def said(*command, timeout=30):
    if command[0] == "ps":
        name, args = ("qemu-system-aarch64", ARGS.replace(" -no-window", "")) if world["window"] else ("qemu-system-aarch64-headless", ARGS)
        return "".join("%5d %sqemu/darwin-aarch64/%s %s\n" % (pid, SDK, name, args % port) for pid, port in world["up"].items()) + "  9 vim qemu-system notes\n"
    if command[0] == "lsof":
        port = world["up"][int(command[4])]
        return "" if int(command[4]) in world["portless"] else "qemu 1 x TCP 127.0.0.1:%d (LISTEN)\nqemu 1 x TCP 127.0.0.1:%d (LISTEN)\n" % (port, port + 1)
    if command[0] == "nettop":
        pid = int(command[-1])
        return (",bytes_in,bytes_out,\nqemu-system-aar.%d,900,900,\ntcp4 127.0.0.1:%d<->127.0.0.1:49628,%d,7,\n"
                "tcp6 ::1.49690<->::1.49677,55,66,\ntcp4 127.0.0.1:%d<->*:*,,,\n") % (pid, world["up"][pid] + 1, world["bytes"][pid], world["up"][pid] + 1)
    if command[1:2] == ("-s",):
        world["up"] = {pid: port for pid, port in world["up"].items() if "emulator-%d" % port != command[2]}
    return ""


m.said = said
m.now = lambda: world["clock"]


def after(minutes, busy=()):
    """Time passes with a look every five minutes, as the service reap does."""
    for _ in range(minutes // 5):
        world["clock"] += 300
        for pid in busy:
            world["bytes"][pid] += 50
        m.reap(False)


world["up"][3], world["portless"] = 5584, {3}
ok("one that lost its port to another is not taken for it", [e["pid"] for e in m.running()] == [1, 2])
del world["up"][3]
ok("reads the adb connection's own traffic and no other", m.moved(m.running()[0]) == 107, m.moved(m.running()[0]))
m.reap(False)
after(25, busy=[2])
ok("under half an hour both stay up", set(world["up"]) == {1, 2})
after(10, busy=[2])
ok("past it the unused one is stopped, and the one in use is not", set(world["up"]) == {2}, world["up"])
with open(m.EVENTS) as f:
    ok("the log has the command that starts it again", json.loads(f.readlines()[-1])["revive"] == SDK + "emulator " + ARGS % 5584)
m.save(m.HOLDS, {"emulator": {"until": world["clock"] + 3601, "why": "long build"}})
after(60)
ok("a hold keeps it up", 2 in world["up"])
after(25)
ok("with half an hour more once the hold ends", 2 in world["up"])
m.save(m.TURNS, {"slots": [{"who": "csync", "needs": ["emulator"], "end": world["clock"] + 2401}]})
after(40)
ok("so does an s4s turn", 2 in world["up"])
world["clock"] += 8 * 3600
m.reap(False)
ok("a night asleep is not use, and is not idle time either", 2 in world["up"])
world["window"] = True
after(60)
ok("one with a window is left alone", 2 in world["up"])
world["window"] = False
said_before, m.said = m.said, lambda *c, **k: "" if c[0] == "nettop" else said(*c, **k)
after(60)
ok("when the traffic cannot be read nothing is stopped", 2 in world["up"])
m.said = said_before
after(40)
ok("and it is, once it can", not world["up"])
print("\n%d failed" % fails)
sys.exit(bool(fails))

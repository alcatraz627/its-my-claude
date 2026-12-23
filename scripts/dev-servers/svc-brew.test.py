#!/usr/bin/env python3
"""svc's brew half, against stand-ins for brew and lsof: need starts a stopped service once, a connection
counts as use, the limit stops it, and a hold keeps it up."""
import importlib.util
import os
import sys
import tempfile

d = tempfile.mkdtemp()
os.environ["SVC_DIR"] = d
spec = importlib.util.spec_from_file_location("svc_brew", os.path.join(os.path.dirname(os.path.realpath(__file__)), "svc-brew.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
fails = 0


def ok(name, good, got=""):
    global fails
    fails += not good
    print(("ok    " if good else "FAIL  ") + name + ("" if good else "  got: %s" % got))


world = {"up": set(), "conn": {}, "clock": 1_000_000.0, "calls": []}


def brew(action, name):
    world["calls"].append((action, name))
    (world["up"].add if action == "start" else world["up"].discard)(name)
    return True, ""


m.brew = brew
m.listening = lambda port: any(m.services()[n]["port"] == port for n in world["up"])
m.connections = lambda port: world["conn"].get(port, 0)
m.now = lambda: world["clock"]
m.limit_hours = lambda: 12.0
m.time.sleep = lambda s: None

ok("an unknown name is refused", m.need("mysql") is not None)
ok("need starts a stopped redis", m.need("redis") is None and "redis" in world["up"] and world["calls"] == [("start", "redis")])
ok("asking again starts nothing", m.need("redis") is None and world["calls"] == [("start", "redis")])
world["clock"] += 11 * 3600
world["conn"][6379] = 1
m.watch()
world["conn"][6379] = 0
world["clock"] += 6 * 3600
r = {x["name"]: x for x in m.rows()}["redis"]
ok("a connection counts as use, so 17 hours after start it is 6 hours unused and stays", r["verdict"] == "idle" and r["unused_h"] == 6.0, r)
world["clock"] += 7 * 3600
m.reap(False)
ok("13 hours unused, the reap stops it", "redis" not in world["up"] and ("stop", "redis") in world["calls"], world["calls"])
m.need("redis")
world["clock"] += 20 * 3600
m.save(m.HOLDS, {"redis": {"until": world["clock"] + 3600, "why": "migration test"}})
m.reap(False)
ok("a hold keeps it up past the limit", "redis" in world["up"])
world["clock"] += 7200
m.reap(False)
ok("when the hold ends the next reap stops it", "redis" not in world["up"])
ok("postgres was never touched", not any(n == "postgresql@17" for _, n in world["calls"]))
world["up"].add("redis")
m.watch()
r = {x["name"]: x for x in m.rows()}["redis"]
ok("one started some other way, long after its last use, counts as just started", r["unused_h"] == 0 and r["verdict"] == "idle", r)
m.brew = lambda action, name: (True, "")     # brew says yes and stops nothing: it never started this copy
said, m.by_hand = [], lambda name: said.append(name)
ok("a copy brew did not start is not called stopped while it still listens", m.down("redis") is not None and said == ["redis"], said)
m.by_hand = lambda name: world["up"].discard(name)
ok("and is stopped by its own tool", m.down("redis") is None and "redis" not in world["up"])
print("\n%d failed" % fails)
sys.exit(bool(fails))

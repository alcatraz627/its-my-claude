#!/usr/bin/env python3
"""The seat-mix planner: the mixes the owner named come out of the right inputs, and a tight window trims them."""
import importlib.util
import os
import sys

spec = importlib.util.spec_from_file_location("seat_mix", os.path.join(os.path.dirname(os.path.realpath(__file__)), "seat-mix.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
fails = 0


def ok(name, good, got=""):
    global fails
    fails += not good
    print(("ok    " if good else "FAIL  ") + name + ("" if good else "  got: %s" % got))


def facts(**kw):
    return dict({"model": "sonnet", "effort": "balanced", "size": "small", "zone": "ok", "pct": 10, "leans": {}}, **kw)


def mix(p):
    return sorted((s["model"], s["effort"]) for s in p["seats"])


p = m.plan(4, 2, 0, facts())
ok("four seats, two of them open to reading, are two sonnet high and two sonnet medium",
   mix(p) == [("sonnet", "high"), ("sonnet", "high"), ("sonnet", "medium"), ("sonnet", "medium")], mix(p))
p = m.plan(3, 2, 1, facts())
ok("a judge and two unclear seats are opus medium and two sonnet high", mix(p) == [("opus", "medium"), ("sonnet", "high"), ("sonnet", "high")], mix(p))
p = m.plan(3, 2, 1, facts(leans={"opus": "less"}))
ok("leaning against Opus gives the judge to sonnet at high", mix(p) == [("sonnet", "high")] * 3, mix(p))
p = m.plan(1, 0, 1, facts(leans={"opus": "ask"}))
ok("an Opus the owner wants to be asked about is not planned, and the plan says why",
   mix(p) == [("sonnet", "high")] and "owner to allow" in p["seats"][0]["why"], p["seats"])
for way in ("less", "ask"):
    p = m.plan(4, 2, 1, facts(model="opus", leans={"opus": way}))
    ok("with Opus the usual sub-agent, a lean of %s keeps every seat off it" % way,
       all(s["model"] == "sonnet" for s in p["seats"]) and any("stands in" in n for n in p["notes"]), p)
p = m.plan(3, 1, 1, facts(model="opus"))
ok("with Opus the usual sub-agent and no lean, the judge and the open goal are Opus and clear work is Sonnet",
   mix(p) == [("opus", "high"), ("opus", "medium"), ("sonnet", "medium")] and not p["notes"], p)
p = m.plan(4, 2, 0, facts(zone="amber", pct=82))
ok("in amber every seat steps down and two run at once",
   mix(p) == [("sonnet", "low"), ("sonnet", "low"), ("sonnet", "medium"), ("sonnet", "medium")] and p["at_once"] == 2, (mix(p), p["at_once"]))
p = m.plan(4, 0, 0, facts(zone="brake"))
ok("at the brake no seat starts", p["at_once"] == 0 and any("brake" in n for n in p["notes"]), p["notes"])
p = m.plan(6, 0, 0, facts())
ok("more seats than the workflow size says so", any("workflow size" in n for n in p["notes"]), p["notes"])
p = m.plan(2, 1, 0, facts(effort="thorough"))
ok("thorough lifts clear seats to high", mix(p) == [("sonnet", "high")] * 2, mix(p))
print("\n%d failed" % fails)
sys.exit(bool(fails))

#!/usr/bin/env python3
"""How to staff a handful of sub-agents: which model and effort each seat gets, from what its task is like and
how much of the 5-hour window is left.

The owner sets the taste once in Appetite (the usual sub-agent model, how hard seats work, the leans); this
turns it into a seat-by-seat plan a session can follow, or say why it did not. It advises and never blocks.

  seat-mix.py N [--unclear K] [--judgment J] [--json]

N seats in all. K of them have a goal open to reading (design, an audit, anything vague); J of them judge or
plan, where Opus earns its cost. The rest are clear, bounded work. Defaults: K=0, J=0.

Inputs: policy ops.subagent_model, ops.seat_effort (lean, balanced, thorough), ops.workflow_size; the live leans
about Opus and several sub-agents at once; the 5-hour zone from usage5h.py.
Test overrides: SEAT_MIX_FACTS (a JSON file holding model, effort, size, zone, leans) skips every live read.
Tests: seat-mix.test.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
FACTS = os.environ.get("SEAT_MIX_FACTS")
STEPS = ["low", "medium", "high"]
# How many seats may run at once in each 5-hour zone; past it, the rest wait for the first to finish.
AT_ONCE = {"ok": None, "amber": 2, "red": 1, "brake": 0, "unknown": None}
SIZE_CAP = {"small": 4, "medium": 11, "large": None}


def pol(key, default):
    r = subprocess.run(["bash", os.path.join(HERE, "pol.sh"), "get", key], capture_output=True, text=True, timeout=10)
    v = r.stdout.strip()
    return v if r.returncode == 0 and v else default


def live_facts():
    """What the plan depends on right now. Any read that fails falls back to the usual default."""
    facts = {"model": pol("ops.subagent_model", "sonnet"), "effort": pol("ops.seat_effort", "balanced"),
             "size": pol("ops.workflow_size", "small"), "zone": "unknown", "pct": None, "leans": {}}
    try:
        sys.path.insert(0, os.path.join(HERE, "..", "usage"))
        import usage5h
        p = usage5h.pressure()
        facts["zone"], facts["pct"] = p.get("zone", "unknown"), p.get("pct")
    except Exception:
        pass
    try:
        sys.path.insert(0, HERE)
        import leans
        for r in leans.evaluated_rows():
            if r.get("applies") and r["way"] != "usual":
                facts["leans"][r["about"].lower()] = r["way"]
    except Exception:
        pass
    return facts


def step(effort, by):
    return STEPS[max(0, min(len(STEPS) - 1, STEPS.index(effort) + by))]


def plan(n, unclear, judgment, f):
    """The seats, judges first, then the unclear, then the clear, each with its model, effort and why."""
    shift = {"lean": -1, "balanced": 0, "thorough": 1}.get(f["effort"], 0)
    tight = f["zone"] in ("amber", "red", "brake")
    if tight:
        shift -= 1
    against = {"less": "leaned against", "ask": "for the owner to allow first"}.get(f["leans"].get("opus"))
    spare = against or ("too dear now" if tight else "")
    model = "sonnet" if f["model"] == "opus" and spare else f["model"]
    opus_ok = not spare and (f["effort"] != "lean" or model == "opus")
    seats = []
    for kind, count in (("judgment", judgment), ("unclear", unclear), ("clear", n - judgment - unclear)):
        for _ in range(max(0, count)):
            if kind == "judgment":
                seats.append({"kind": kind, "model": "opus", "effort": "medium", "why": "a call to judge or plan"} if opus_ok else
                             {"kind": kind, "model": model, "effort": step("high", min(shift, 0)),
                              "why": "a call to judge or plan; Opus is " + (spare or "too dear for lean seats")})
            elif kind == "unclear":
                seats.append({"kind": kind, "model": model, "effort": step("high", min(shift, 0)) if shift < 1 else "high",
                              "why": "a goal open to reading"})
            else:
                # Opus earns its cost on judging and on open goals, so clear work stays on Sonnet even when Opus is the usual one.
                seats.append({"kind": kind, "model": "sonnet" if model == "opus" else model, "effort": step("medium", shift),
                              "why": "clear, bounded work"})
    notes = []
    if model != f["model"]:
        notes.append("Sonnet stands in for Opus, your usual sub-agent: Opus is %s." % spare)
    at_once = AT_ONCE.get(f["zone"])
    if at_once == 0:
        notes.append("The 5-hour window is at the brake: start no seats; wait for the reset.")
    elif at_once and n > at_once:
        notes.append("Run %d at a time: the 5-hour window is %s." % (at_once, f["zone"]))
    if at_once != 0 and f["leans"].get("several sub-agents at once") == "less" and n > min(at_once or 2, 2):
        at_once = min(at_once or 2, 2)
        notes.append("Run %d at a time: the owner leans against several at once." % at_once)
    cap = SIZE_CAP.get(f["size"])
    if cap and n > cap:
        notes.append("%d seats is over the %s workflow size (%d at most); merge some." % (n, f["size"], cap))
    return {"seats": seats, "at_once": at_once, "notes": notes, "facts": f}


def words(p):
    groups = {}
    for s in p["seats"]:
        groups.setdefault((s["model"], s["effort"], s["why"]), 0)
        groups[(s["model"], s["effort"], s["why"])] += 1
    lines = ["%d × %s %s · %s" % (c, m, e, why) for (m, e, why), c in groups.items()]
    f = p["facts"]
    head = "Seat mix (5h %s%s, effort %s, usual %s):" % (f["zone"], "" if f["pct"] is None else " at %d%%" % f["pct"], f["effort"], f["model"])
    return "\n".join([head] + ["  " + l for l in lines] + p["notes"])


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    def opt(name):
        return int(argv[argv.index(name) + 1]) if name in argv else 0
    if not args or not args[0].isdigit():
        print(__doc__.strip().split("\n\n")[1])
        return 2
    n = int(args[0])
    unclear, judgment = opt("--unclear"), opt("--judgment")
    if unclear + judgment > n:
        print("--unclear and --judgment add up to more than %d seats" % n, file=sys.stderr)
        return 2
    f = json.load(open(FACTS)) if FACTS else live_facts()
    p = plan(n, unclear, judgment, f)
    print(json.dumps(p) if "--json" in argv else words(p))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

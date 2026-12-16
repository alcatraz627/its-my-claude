"""Resolve one complete Pace revision. Only pol.sh installs a candidate."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pace_rules as rules

KEY = "ops.weekpace_schedule"
ROOT = Path(os.environ.get("POL_ROOT", Path.home()/".claude/policy"))
STORE = ROOT/"policy.json"
LAST = ROOT/"pace.last"
PRIOR = ROOT/"pace.previous"
ERRORS = (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, OverflowError, RecursionError)


def read(path):
    return json.loads(path.read_bytes())


def imported(entries, zone, at):
    registry = {r["key"]: r for r in read(ROOT/"registry.json")}
    values, timers = {}, {}
    for k, suffix in rules.LEGACY.items():
        key = "ops.weekpace"+suffix
        e = entries.get(key, {})
        default = registry[key]["default"]
        v = e.get("value", default)
        if "until" in e:
            if e["until"] <= at:
                v = e["then"]
            else:
                timers[k] = {"until": e["until"], "then": e["then"]}
        values[k] = v
    return rules.validate(dict(version=1, revision=0, active="imported", schedules={
        "imported": dict(name="Imported pace", zone=zone, legacy=values, timers=timers)}))


def snapshot(path):
    try:
        return rules.validate(read(path))
    except ERRORS:
        return None


def resolve(zone, at, hook=False):
    try:
        store = read(STORE) if STORE.exists() else {}
        entries = store.get("global", {})
        if KEY in entries:
            return rules.validate(entries[KEY]["value"]), None
        if not LAST.exists() and not PRIOR.exists() and not (ROOT/"pace.active").exists():
            return (None if hook else imported(entries, zone, at)), None
    except ERRORS:
        entries = None
    valid = [b for b in (snapshot(LAST), snapshot(PRIOR)) if b]
    if valid:
        bank = max(valid, key=lambda b: b["revision"])
        return bank, "Can’t read Pace. Using saved revision %d." % bank["revision"]
    if entries and any("ops.weekpace"+x in entries for x in rules.LEGACY.values()):
        try:
            return imported(entries, zone, at), "Can’t read Pace. Using previous hour settings."
        except ERRORS:
            pass
    return dict(version=1, revision=0, active="recovery", schedules={"recovery": dict(
        name="Recovery", mode="always", zone="UTC", aim_range=[1, 100], rules=[],
        base=dict(aim=dict(shape="fixed", value=70), slowdown=dict(width=5, power=1)))}), \
        "Can’t read saved settings. Using 70% with 5 points of slowing."


def fingerprint(bank):
    return hashlib.sha256(json.dumps(bank, sort_keys=True).encode()).hexdigest()


def load(zone, at):
    bank, warning = resolve(zone, at)
    prior = snapshot(PRIOR)
    if prior and prior["revision"] >= bank["revision"]:
        prior = None
    return dict(bank=bank, zone=zone, warning=warning, token=fingerprint(bank), previous=prior)


def prepare(request, at):
    # pol.sh holds the same directory lock used for every other policy key.
    current, warning = resolve(request["zone"], at)
    rules.require(not warning or current["revision"] > 0, "Repair the policy file before saving.")
    bank = rules.validate(request["bank"])
    rules.trial_formulas(bank)
    rules.require(bank["revision"] == current["revision"] and request["token"] == fingerprint(current),
                  "Pace changed elsewhere. Reset to reload before saving.")
    store = read(STORE) if STORE.exists() else {"global": {}, "projects": {}}
    rules.require(type(store) is dict and type(store.get("global", {})) is dict, "Repair the policy file before saving.")
    if bank.get("override"):
        override = bank["override"]
        if override != current.get("override"):
            rules.require(override["end_at"] > at, "Choose a later end time.")
        elif override["end_at"] <= at:
            bank.pop("override")
    bank["revision"] += 1
    rules.validate(bank)
    from datetime import datetime, timezone
    store.setdefault("global", {})[KEY] = dict(value=bank, at=datetime.fromtimestamp(at, timezone.utc).isoformat())
    return {"store": store, "previous": current}


if __name__ == "__main__":
    try:
        request = json.loads(sys.stdin.buffer.read(rules.LIMIT*2+1))
        print(json.dumps(prepare(request, int(sys.argv[1])), allow_nan=False))
    except ERRORS as exc:
        sys.exit("Pace · "+str(exc)[:400])

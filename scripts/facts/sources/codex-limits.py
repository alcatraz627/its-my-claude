#!/usr/bin/env python3
"""Codex's limits from its account read. Windows are told apart by their length, because Codex moves the week
between its first and second slot depending on whether the plan has a 5-hour window."""
import importlib.util
import json
import os
import re
import time

GATE = os.path.expanduser("~/.claude/adapters/codex/bin/codex-usage-gate.py")
WEEK, FIVE = 10080, 300


def live():
    """Ask Codex, and leave the answer where the Codex gate keeps its own copy, so both agree."""
    os.environ["PATH"] = os.pathsep.join(["/opt/homebrew/bin", os.path.expanduser("~/.local/bin"), os.environ.get("PATH", "")])
    spec = importlib.util.spec_from_file_location("gate", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    if gate.MUTE.exists():
        raise SystemExit("the owner has muted the Codex usage read")
    if gate.CACHE.exists() and time.time() - gate.CACHE.stat().st_mtime < 600:
        return json.loads(gate.CACHE.read_text()), gate.CACHE.stat().st_mtime
    got = gate.read_live()
    if not got.get("rateLimits"):
        raise SystemExit("Codex answered without any limits")
    tmp = gate.CACHE.with_suffix(".new")
    tmp.write_text(json.dumps(got))
    os.replace(tmp, gate.CACHE)
    return got, time.time()


def windows(limit):
    out = {}
    for slot in ("primary", "secondary"):
        w = (limit or {}).get(slot)
        if not isinstance(w, dict) or w.get("usedPercent") is None:
            continue
        mins = w.get("windowDurationMins") or (WEEK if slot == "secondary" else 0)
        out["week" if mins >= WEEK else "five_hour" if mins == FIVE else "other"] = w
    return out


def reading(w, at):
    pct = float(w["usedPercent"])
    answer = {"value": round(pct), "unit": "percent", "at": at, "resets_at": w.get("resetsAt")}
    if os.environ.get("GCC_WHEN") == "1":
        answer["more"] = {"raw_percent": pct}
    return answer


fixed = os.environ.get("FACTS_CODEX_FILE")
got, at = (json.load(open(fixed)), time.time()) if fixed else live()
main = windows(got.get("rateLimits"))
if "week" not in main:
    raise SystemExit("Codex reports no weekly limit")
out = {"codex.week": reading(main["week"], at),
       "codex.five_hour": reading(main["five_hour"], at) if "five_hour" in main
       else {"value": None, "at": at, "why": "this plan has no 5-hour limit"}}
for lid, limit in (got.get("rateLimitsByLimitId") or {}).items():
    if lid != (got["rateLimits"] or {}).get("limitId") and "week" in windows(limit):
        name = limit.get("limitName") or lid
        out["codex.week." + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")] = reading(windows(limit)["week"], at)
# Codex can refuse work for a reason the percentages do not show, so that travels with the week.
if got["rateLimits"].get("rateLimitReachedType") or got.get("ordinaryUsageAllowed") is False:
    out["codex.week"].setdefault("more", {})["refused"] = got["rateLimits"].get("rateLimitReachedType") or "usage not allowed"
print(json.dumps(out))

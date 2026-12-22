#!/usr/bin/env python3
"""What keeping a session warm costs, and what letting it go cold costs, per model at list price.

Keep-warm's own log says when it woke a session and what for, so a ping is never confused with the owner's work.
A ping counts only when the session did nothing else in that turn. A cold start is the first reply after an hour
away that wrote its context again instead of reading it."""
import datetime as dt
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "usage"))
from prices import cost as price  # noqa: E402

HOME = os.path.expanduser("~")
ROOT = os.environ.get("FACTS_PROJECTS", os.path.join(HOME, ".claude", "projects"))
EVENTS = os.environ.get("FACTS_KEEPWARM", os.path.join(HOME, ".claude", "keepwarm", "events.jsonl"))
DAYS = 14
COLD_GAP_S = 3600
COLD_TOKENS = 20000
FEWEST = 8          # fewer than this is an anecdote, not a range


def wakes(oldest):
    """{session: [(time, "ping" or "checkpoint")]} from keep-warm's log."""
    out = {}
    with open(EVENTS) as f:
        for line in f:
            try:
                e = json.loads(line)
                at = dt.datetime.fromisoformat(e["ts"]).timestamp()
            except (ValueError, KeyError, TypeError):
                continue
            if e.get("ev") == "wake" and at >= oldest and e.get("action") in ("warm", "dump", "mini"):
                out.setdefault(e["sid"], []).append((at, "ping" if e["action"] == "warm" else "checkpoint"))
    return out


def turns(path):
    """The transcript as (time, "prompt") and (time, "reply", model, usage, used a tool), each reply once."""
    rows, seen = [], {}
    with open(path, errors="ignore") as f:
        for line in f:
            if '"assistant"' not in line and '"user"' not in line:
                continue
            try:
                o = json.loads(line)
                at = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            m = o.get("message") or {}
            body = m.get("content")
            parts = [b for b in body if isinstance(b, dict)] if isinstance(body, list) else []
            if o.get("isSidechain"):
                continue
            if o.get("type") == "user" and not any(b.get("type") == "tool_result" for b in parts):
                rows.append([at, "prompt"])
            elif o.get("type") == "assistant" and m.get("usage") and str(m.get("model")).startswith("claude-"):
                tool = any(b.get("type") == "tool_use" for b in parts)
                if m.get("id") in seen:               # one reply is written once per part
                    seen[m["id"]][4] |= tool
                    continue
                rows.append([at, "reply", m["model"], m["usage"], tool])
                seen[m.get("id")] = rows[-1]
    return rows


def measure(rows, woken, oldest, add):
    last = None
    for r in rows:
        if r[1] != "reply":
            continue
        u = r[3]
        wrote, read = u.get("cache_creation_input_tokens") or 0, u.get("cache_read_input_tokens") or 0
        if r[0] >= oldest and last and r[0] - last > COLD_GAP_S and wrote > max(read, COLD_TOKENS):
            add("cold", r[2], price(r[2], {k: v for k, v in u.items() if k.startswith("cache_creation")}))
        last = r[0]
    for n, (at, kind) in enumerate(woken):
        stop = woken[n + 1][0] if n + 1 < len(woken) else float("inf")
        turn = []
        for r in rows:
            if r[0] < at - 2 or r[0] >= stop:
                continue
            if r[1] == "prompt" and turn:
                break
            if r[1] == "reply":
                turn.append(r)
        if not turn or turn[0][0] - at > 600 or kind == "ping" and (len(turn) > 1 or turn[0][4]):
            continue
        costs = [price(r[2], r[3]) for r in turn]
        add(kind, turn[0][2], None if None in costs else sum(costs))


def spread(costs):
    """The middle, and the range most of them fall in."""
    c = sorted(costs)
    return {"mid": round(c[len(c) // 2], 3), "low": round(c[len(c) // 10], 3), "high": round(c[min(len(c) - 1, len(c) * 9 // 10)], 3), "n": len(c)}


def main():
    oldest, found = time.time() - DAYS * 86400, {"cold": {}, "ping": {}, "checkpoint": {}}

    def add(kind, model, usd):
        if usd is not None:
            found[kind].setdefault(model, []).append(usd)

    woken = wakes(oldest)
    for path in glob.glob(ROOT + "/*/*.jsonl"):
        if os.path.getmtime(path) >= oldest:
            measure(turns(path), woken.get(os.path.basename(path)[:-6], []), oldest, add)
    out = {}
    for kind, models in found.items():
        shown = {m: spread(c) for m, c in models.items() if len(c) >= FEWEST}
        most = max(shown, key=lambda m: shown[m]["n"]) if shown else None
        out["keepwarm." + kind] = {"value": shown[most]["mid"], "unit": "dollars", "more": {"models": shown, "days": DAYS}} if most \
            else {"value": None, "why": "fewer than %d in %d days" % (FEWEST, DAYS)}
    print(json.dumps(out))


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Tokens each Claude model used on this Mac this week, and their worth per point of the weekly meter.

Transcripts are large, so each run reads only what was added since the last. Other devices on the same plan
are not seen here: the worth is what this Mac spent while the meter rose, not the plan's exchange rate."""
import bisect
import datetime as dt
import glob
import hashlib
import json
import os
import sys
import time

import meterlog

HOME = os.path.expanduser("~")
ROOT = os.environ.get("FACTS_PROJECTS", os.path.join(HOME, ".claude", "projects"))
STATE = os.path.join(os.environ.get("FACTS_ROOT", os.path.join(HOME, ".claude", "facts")), "state", "claude-tokens.json")
KEEP_S = 8 * 86400
# Dollars per million tokens at list price: input, output, cached read. A cache write is 1.25 times input
# for five minutes and 2 times for an hour. A model missing here is counted and never priced at zero.
PRICE = {"claude-opus-5-5": (4, 20, .2), "claude-opus-5": (5, 25, .5), "claude-sonnet-5-5": (2, 10, .2), "claude-sonnet-5": (2, 10, .2),
         "claude-fable-5-2": (10, 50, .25), "claude-fable-5-1": (10, 50, .25), "claude-haiku-5-5": (1, 5, .1), "claude-haiku-4-5": (1, 5, .1)}


def price(model, u):
    p = PRICE.get(model)
    if not p:
        return None
    write = u.get("cache_creation_input_tokens") or 0
    hour = min(write, (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
    return (((u.get("input_tokens") or 0) + 1.25 * (write - hour) + 2 * hour) * p[0]
            + (u.get("output_tokens") or 0) * p[1] + (u.get("cache_read_input_tokens") or 0) * p[2]) / 1e6


def collect(state, oldest):
    """Add every reply written since the last run. Rows are [time, model, output tokens, dollars or null]."""
    seen, rows, files = set(state.get("seen") or []), state.get("rows") or [], state.get("files") or {}
    kept = {}
    for path in glob.glob(ROOT + "/**/*.jsonl", recursive=True):
        try:
            size, changed = os.path.getsize(path), os.path.getmtime(path)
        except OSError:
            continue
        if changed < oldest:
            continue
        at = files.get(path, 0)
        at = 0 if at > size else at
        if at < size:
            with open(path, "rb") as f:
                f.seek(at)
                chunk = f.read()
            end = chunk.rfind(b"\n") + 1          # a line still being written waits for the next run
            at += end
            for line in chunk[:end].splitlines():
                if b'"usage"' not in line or b'"assistant"' not in line:
                    continue
                try:
                    o = json.loads(line)
                    m, u = o["message"], o["message"]["usage"]
                    when = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
                except (ValueError, KeyError, TypeError):
                    continue
                model = m.get("model") or ""
                if o.get("type") != "assistant" or when < oldest or not model.startswith("claude-"):
                    continue
                key = hashlib.md5(str(m.get("id") or o.get("uuid")).encode()).hexdigest()[:12]
                if key in seen:                    # one reply is written once per part, and again in a resumed session
                    continue
                seen.add(key)
                rows.append([round(when), model, u.get("output_tokens") or 0, price(model, u), key])
        kept[path] = at
    rows = [r for r in rows if r[0] >= oldest]
    return {"v": 1, "files": kept, "rows": rows, "seen": [r[4] for r in rows]}


def worth(rows, climb):
    """Dollars per point over the whole climb, and the lowest and highest over stretches of at least five points."""
    rows = sorted((r[0], r[3] or 0) for r in rows)
    times, total = [r[0] for r in rows], [0]
    for r in rows:
        total.append(total[-1] + r[1])
    spent = lambda a, b: total[bisect.bisect(times, b)] - total[bisect.bisect(times, a)]
    parts, i = [], 0
    for j in range(1, len(climb)):
        if climb[j][1] - climb[i][1] >= 5:
            parts.append(spent(climb[i][0], climb[j][0]) / (climb[j][1] - climb[i][1]))
            i = j
    if len(parts) < 4:
        return None
    return spent(climb[0][0], climb[-1][0]) / (climb[-1][1] - climb[0][1]), min(parts), max(parts)


def main():
    try:
        with open(STATE) as f:
            state = json.load(f)
        state = state if state.get("v") == 1 else {}
    except (OSError, ValueError):
        state = {}
    state = collect(state, time.time() - KEEP_S)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".new", "w") as f:
        json.dump(state, f)
    os.replace(STATE + ".new", STATE)
    weeks = meterlog.climbs(9)
    live = [r for r in weeks if r > time.time()]
    if not live:
        raise SystemExit("no reading of this week yet")
    reset = max(live, key=lambda r: weeks[r][-1][0])
    week = [r for r in state["rows"] if r[0] >= reset - 7 * 86400]
    models, unpriced = {}, 0
    for _, model, out, usd, _key in week:
        m = models.setdefault(model, {"replies": 0, "output": 0, "usd": 0.0})
        m["replies"] += 1
        m["output"] += out
        if usd is None:
            m["usd"], unpriced = None, unpriced + out
        elif m["usd"] is not None:
            m["usd"] = m["usd"] + usd
    for m in models.values():
        m["usd"] = m["usd"] if m["usd"] is None else round(m["usd"], 2)
    total = sum(m["output"] for m in models.values())
    w = worth(week, weeks[reset])
    point = {"value": None, "why": "not enough of this week yet"}
    if total and unpriced / total > .02:
        point = {"value": None, "why": "a model has no price yet"}
    elif w:
        point = {"value": round(w[0], 1), "unit": "dollars", "resets_at": reset,
                 "more": {"low": round(w[1], 1), "high": round(w[2], 1), "from": weeks[reset][0][1], "to": weeks[reset][-1][1]}}
    print(json.dumps({"claude.tokens": {"value": total, "unit": "output tokens", "resets_at": reset, "more": {"models": models}}, "claude.point": point}))


sys.exit(main())

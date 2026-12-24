"""Read-only Pace requests. A batch pins both the clock and the reading."""
import bisect
import glob
import gzip
import json
import os
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pace_rules as rules
import pace_store as store
import weekpace as wp


def replay():
    streams = {}
    with open("/etc/localtime", "rb") as source:
        clock = ZoneInfo.from_file(source)
    # oldest first, since a week started again early can only be told from the order of the readings
    for path in sorted(glob.glob(wp.HISTORY+"*.gz"), key=os.path.getmtime)+[wp.HISTORY]:
        try:
            with (gzip.open if path.endswith(".gz") else open)(path, "rt", errors="replace") as f:
                for line in f:
                    m = wp.HISTORY_ROW.match(line)
                    if not m:
                        continue
                    try:
                        civil = datetime.fromisoformat(m[1])
                        local = civil.replace(tzinfo=clock)
                        if local.utcoffset() != local.replace(fold=1).utcoffset():
                            continue
                        at = int(local.timestamp())
                        used, end = int(m[2]), int(m[3])
                        if end-wp.WEEK_S <= at < end and 0 <= used <= 150:
                            meter, rows = streams.setdefault(end, (wp.Climb(), {}))
                            rows[at] = meter.read(line, used)
                    except (OverflowError, ValueError):
                        continue
        except (OSError, EOFError):
            continue
    for end, (_, rows) in streams.items():
        yield dict(reset=end, rows=thin(sorted(rows.items())))


def thin(rows, every=60):
    """The same week with about a row a minute. The meter is read every second, and what the chart reads is kept: each
    change, both sides of a gap, and the ends."""
    kept = []
    for i, (at, used) in enumerate(rows):
        after = rows[i+1] if i+1 < len(rows) else None
        if not kept or after is None or used != kept[-1][1] or after[1] != used or after[0]-at > every or at-kept[-1][0] >= every:
            kept.append((at, used))
    return kept


def boundaries(bank, reset):
    start = reset-wp.WEEK_S
    for i in range(8):
        yield start+86400*i
    o = bank.get("override")
    if o:
        yield o["start_at"]
        yield o["end_at"]
    for s in [bank["schedules"][bank["active"]]] + ([o["schedule"]] if o else []):
        zone = ZoneInfo(s["zone"])
        day = datetime.fromtimestamp(start, zone).date()
        clocks = {"00:00"}
        if "legacy" in s:
            for h in range(24):
                clocks.add("%02d:00" % h)
            for t in s.get("timers", {}).values():
                yield t["until"]
        for r in s.get("rules", []):
            w = r["when"]
            clocks.update(w.get("hours", []))
            for x in w.get("since_reset_hours", {}).values():
                yield start+3600*x
            for x in w.get("until_reset_hours", {}).values():
                yield reset-3600*x
        for i in range(9):
            for clock in clocks:
                yield rules.edge(zone, day+timedelta(days=i), clock)


def usual_rate(reset):
    """Points an hour on the owner's usual day of use, from the same forecast the Usage page shows, or None without one.
    The last two hours stretched over days would say the week runs out long before that forecast does."""
    path = os.path.join(os.environ.get("FACTS_ROOT", os.path.expanduser("~/.claude/facts")), "now", "claude.outlook.json")
    try:
        with open(path) as f:
            fact = json.load(f)
        if fact["state"] == "good" and fact["resets_at"] == reset and wp.now() <= fact["good_until"]:
            return fact["more"]["usual_day"]/24
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def batch(q):
    bank = rules.validate(q["bank"])
    saved = rules.validate(q["saved"]) if q.get("saved") else None
    now = q.get("now", wp.now())
    meter = q.get("meter") if "now" in q else wp.week()
    reset = q.get("reset") or (meter and meter["reset"]) or int(now//86400+4)*86400
    if not q.get("replay") and "cursor" in q:
        reset += int((q["cursor"]-(reset-wp.WEEK_S))//wp.WEEK_S)*wp.WEEK_S
    if meter and meter["reset"] != reset:
        meter = None
    rows = q.get("rows", [])
    rate = q.get("rate")
    if meter and "now" not in q and not q.get("replay"):
        rows = wp.history(reset, wp.PREVIEW_TAIL)
        rate = usual_rate(reset)
        if rate is None:
            rate = wp.burn(rows, meter["pct"])
    rows = sorted((t, p) for t, p in rows if reset-wp.WEEK_S <= t < reset and 0 <= p <= 150)
    times = [r[0] for r in rows]
    cursor = min(reset-1, max(reset-wp.WEEK_S, q.get("cursor", now)))
    lo, hi = max(reset-wp.WEEK_S, q.get("from", reset-wp.WEEK_S)), min(reset, q.get("to", reset))
    if hi <= lo:
        raise ValueError("These dates are outside the reset week.")
    cursor = min(hi-1, max(lo, cursor))
    dates = {lo+(hi-lo)*i/320 for i in range(320)} | {cursor, hi-1}
    for doc in [bank, saved]:
        if doc:
            for t in boundaries(doc, reset):
                dates.update(x for x in [t-1, t, t+1] if lo <= x < hi)
    if q.get("replay"):
        for (a, _), (b, _) in zip(rows, rows[1:]):
            if b-a > wp.STALE_S:
                dates.update(t for t in (a, a+wp.STALE_S+1, b) if lo <= t < hi)
    if lo <= now < hi:
        dates.add(now)

    def reading(t):
        if meter and t >= now and not q.get("replay"):
            return (meter["pct"] if t == now else None if rate is None else
                    min(100, meter["pct"]+rate*(t-now)/3600)), meter["age_s"]
        idx = bisect.bisect_right(times, t)-1
        if idx >= 0 and t-times[idx] <= wp.STALE_S:
            return rows[idx][1], 0
        return None, 0

    points, issues = [], set()
    try:
        rules.trial_formulas(bank)
    except ValueError as exc:
        issues.add(str(exc))
    for at in sorted(dates):
        p, age = reading(at)
        trial = q.get("trial") if at == cursor else None
        b = rules.evaluate(bank, at, reset, p if trial is None else trial, age if trial is None else 0)
        if at == cursor:
            current = b
        old = rules.evaluate(saved, at, reset, p, age) if saved else None
        show = b["active"] or b["mode"] == "off"
        points.append(dict(at=at, aim=b["aim"] if show else None, start=b["start"] if show else None,
                           limit=b["limit"] if b["active"] else None, pct=p, projected=at > now,
                           saved=old["aim"] if old and old["active"] else None))
        issues.update(b["errors"])
    result = dict(points=points, current=current, reset=reset, now=now, lo=lo, hi=hi,
                  assumed=not meter and not q.get("replay"), age=meter and meter["age_s"], errors=sorted(issues))
    if q.get("replay") and rows:
        result["history"] = []
        for doc in (saved or bank, bank):
            first, stop, left = None, None, None
            for at, p in rows:
                z = rules.evaluate(doc, at, reset, p)["zone"]
                if z in ("slow", "over", "stop") and first is None:
                    first = at
                if z == "stop":
                    stop, left = at, max(0, 100-p)
                    break
            result["history"].append(dict(first=first, stop=stop, left=left, last=rows[-1][0],
                                          unused=max(0, 100-rows[-1][1]),
                                          gaps=sum(b-a > 1800 for a, b in zip(times, times[1:]))))
    return result


def main(argv):
    try:
        if argv[0] == "load":
            result = store.load(argv[1], wp.now())
        elif argv[0] == "replay":
            result = sorted(replay(), key=lambda s: -s["reset"])
        else:
            result = batch(json.load(sys.stdin))
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    except store.ERRORS as err:
        print(str(err)[:400], file=sys.stderr)
        return 2
    return 0

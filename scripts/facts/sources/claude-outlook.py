#!/usr/bin/env python3
"""When the Claude week would run out if the coming days look like the owner's usual ones.

Use comes in bursts, so a straight line through this week says little. This takes how far the meter rose on
each past day with real use. The slowest and quickest of those days give the late and early answer, or the
middle half of them once there are enough. It is a range from their own days and not a probability."""
import json
import time

import meterlog

NEED = 5          # fewer days than this is not a habit
MANY = 12         # from here on the odd extreme day is left out


def rises(weeks):
    """Points gained on each full day of use. Days after a week ran out are left out: they were idle for that reason."""
    out, today = [], time.strftime("%Y-%m-%d")
    for readings in weeks.values():
        top = {}
        for at, pct in readings:
            top[time.strftime("%Y-%m-%d", time.localtime(at))] = pct
        before = None
        for day in sorted(top):
            if before is not None and before < 95 and day != today and top[day] - before >= 1:
                out.append(top[day] - before)
            before = top[day]
    return sorted(out)


weeks = meterlog.climbs(21)
reset = meterlog.live_reset(weeks)
if not reset:
    raise SystemExit("no reading of this week yet")
pct, days = weeks[reset][-1][1], rises(meterlog.same_account(weeks, reset))
if len(days) < NEED:
    print(json.dumps({"claude.outlook": {"value": None, "why": "only %d days of use to go on" % len(days)}}))
else:
    quick, slow = (days[(3 * len(days)) // 4], days[len(days) // 4]) if len(days) >= MANY else (days[-1], days[0])
    ends = [time.time() + (100 - pct) / d * 86400 for d in (quick, slow)]
    print(json.dumps({"claude.outlook": {"value": round(ends[0]), "unit": "time", "resets_at": reset,
                      "more": {"early": round(ends[0]), "late": round(ends[1]), "from": pct, "days": len(days), "slow_day": slow, "quick_day": quick,
                               "usual_day": days[len(days) // 2]}}}))

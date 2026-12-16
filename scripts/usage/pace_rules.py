"""Weekly schedules shared by the hook, preview and history."""
import json
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pace_formula as formula

WEEK = 604800
DAYS = "mon tue wed thu fri sat sun".split()
LIMIT = 524288
LEGACY = {"mode": "", "aim": "_aim_pct", "ramp": "_ramp_pct", "daily": "_daily_pct",
          "from": "_from_hour", "to": "_to_hour", "day_aim": "_day_aim_pct", "blocks": "_blocks"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, required, optional=""):
    require(type(obj) is dict, "Expected a group of fields.")
    missing = set(required.split()) - obj.keys()
    extra = obj.keys() - set((required+" "+optional).split())
    require(not missing, "Missing " + ", ".join(sorted(missing)))
    require(not extra, "Unrecognized field " + ", ".join(sorted(extra)))


def number(n, a, b, label, integer=False):
    require((type(n) is int or (not integer and type(n) is float)) and a <= n <= b,
            "%s must be between %s and %s." % (label, a, b))
    return n


def identity(key):
    require(isinstance(key, str) and re.fullmatch("[A-Za-z0-9_-]{1,80}", key), "Invalid ID.")


def name(s):
    require(isinstance(s, str) and s.strip() and len(s) <= 80 and s.isprintable(), "Enter a short name.")


def validate_aim(a, base=False):
    op = "set" if base else a["op"]
    require(op in ("set", "add", "min", "max"), "Choose a change to the aim.")
    low = -100 if op == "add" else 0
    kind = a["shape"]
    head = "shape " if base else "shape op "
    if kind == "fixed":
        fields(a, head+"value")
        number(a["value"], low, 100, "Value")
    elif kind == "week":
        fields(a, head+"offset")
        require(op != "add", "Follow week needs a target or a bound.")
        number(a["offset"], -100, 100, "Offset")
    elif kind in ("line", "curve"):
        rate = "rate_per_hour" in a
        fields(a, head+"basis "+("start rate_per_hour" if rate else "points"), "step_minutes easing")
        require(a["basis"] in ("block", "week"), "Choose the time span.")
        if "step_minutes" in a:
            number(a["step_minutes"], 1, 10080, "Step minutes", True)
        easing = a.get("easing", "straight")
        if rate:
            require(kind == "line" and easing == "straight", "A rate needs a straight line.")
            number(a["start"], low, 100, "Start")
            number(a["rate_per_hour"], -1000000, 1000000, "Rate")
        else:
            points = a["points"]
            require(type(points) is list and 2 <= len(points) <= (2 if kind == "line" else 8), "Check the number of points.")
            prev = -1
            for p in points:
                require(type(p) is list and len(p) == 2 and number(p[0], 0, 1, "Position") > prev, "Put points in increasing order.")
                prev = p[0]
                number(p[1], low, 100, "Point")
            require(points[0][0] == 0 and prev == 1, "Points must begin at 0 and end at 1.")
            modes = easing if isinstance(easing, list) else [easing]*(len(points)-1)
            require(len(modes) == len(points)-1 and all(x in ("straight", "round") for x in modes), "Check segment shapes.")
    elif kind in ("formula", "share"):
        fields(a, head+"fallback "+("text" if kind == "formula" else "fraction"))
        number(a["fallback"], low, 100, "Fallback")
        if kind == "formula":
            formula.parse(a["text"], base)
        else:
            require(not base and op in ("set", "add"), "Share left sets or adds to the aim.")
            number(a["fraction"], 0, 1, "Share")
    else:
        raise ValueError("Choose a number source.")


def validate_slow(s, base=False):
    fields(s, "width power" if base else "", "width power")
    require(s, "Choose a slowdown.")
    if "width" in s:
        number(s["width"], 1, 30, "Slow over")
    if "power" in s:
        require(number(s["power"], 1, 2, "Pressure") in (1, 2), "Choose steady or gentle.")


def validate_when(w):
    fields(w, "", "hours weekdays dates since_reset_hours until_reset_hours ahead_pp")
    if "hours" in w:
        h = w["hours"]
        require(type(h) is list and len(h) == 2 and h[0] != h[1] and
                all(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t) for t in h), "Choose different hours or All day.")
    if "weekdays" in w:
        days = w["weekdays"]
        require(type(days) is list and days and len(set(days)) == len(days) and all(x in DAYS for x in days), "Pick a day.")
    if "dates" in w:
        dates = w["dates"]
        require(type(dates) is list and len(dates) == 2 and all(date.fromisoformat(x).isoformat() == x for x in dates)
                and dates[0] <= dates[1], "Check the first and last dates.")
    for key in ("since_reset_hours", "until_reset_hours", "ahead_pp"):
        if key in w:
            r = w[key]
            fields(r, "", "min max_exclusive")
            lo, hi = (-100, 150) if key == "ahead_pp" else (0, 168)
            for n in r.values():
                number(n, lo, hi, key)
            require(r and r.get("min", -101) < r.get("max_exclusive", 169), "Put the smaller bound first.")


def validate_schedule(s):
    name(s["name"])
    try:
        ZoneInfo(s["zone"])
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise ValueError("Choose a named time zone.")
    if "legacy" in s:
        fields(s, "name zone legacy", "timers")
        fields(s["legacy"], " ".join(LEGACY))
        for key, timer in s.get("timers", {}).items():
            require(key in LEGACY, "Unknown timer.")
            fields(timer, "until then")
            number(timer["until"], 0, 9999999999, "Expiry")
        for key, v in s["legacy"].items():
            for item in [v, s.get("timers", {}).get(key, {}).get("then", v)]:
                if key == "mode":
                    require(item in ("off", "always", "overnight"), "Invalid legacy mode.")
                elif key == "blocks":
                    require(type(item) is str and len(item) <= 200 and (item == "none" or
                            all(re.fullmatch(r"(?:[01]?[0-9]|2[0-3])-(?:[01]?[0-9]|2[0-3]):(?:w[0-9]{1,2}|(?:100|[1-9]?[0-9])(?:>(?:100|[1-9]?[0-9]))?)(?:/[1-9][0-9]?)?(?:@(?:wd|20[0-9]{2}-[01][0-9]-[0-3][0-9]))?", p)
                                for p in item.split(","))), "Invalid legacy hours.")
                else:
                    lo, hi = {"aim": (2, 100), "ramp": (1, 30), "daily": (0, 30),
                              "from": (0, 23), "to": (0, 23), "day_aim": (0, 100)}[key]
                    number(item, lo, hi, key, True)
        return
    fields(s, "name zone mode aim_range base rules", "stop")
    require(s["mode"] in ("always", "in_blocks", "off") and type(s.get("stop", True)) is bool, "Invalid mode or stop switch.")
    bounds = s["aim_range"]
    require(type(bounds) is list and len(bounds) == 2 and number(bounds[0], 1, 100, "Minimum") <= number(bounds[1], 1, 100, "Maximum"), "Check the aim range.")
    fields(s["base"], "aim slowdown")
    validate_aim(s["base"]["aim"], True)
    validate_slow(s["base"]["slowdown"], True)
    seen = set()
    require(type(s["rules"]) is list and len(s["rules"]) <= 64, "Use up to 64 rules.")
    for r in s["rules"]:
        fields(r, "id name enabled when", "aim slowdown blend")
        try:
            identity(r["id"])
            require(r["id"] not in seen, "Duplicate rule ID.")
            seen.add(r["id"])
            name(r["name"])
            require(type(r["enabled"]) is bool and ("aim" in r or "slowdown" in r), "Change the aim or slowdown.")
            validate_when(r["when"])
            if "aim" in r:
                validate_aim(r["aim"])
            if "slowdown" in r:
                validate_slow(r["slowdown"])
            blend = r.get("blend", {})
            fields(blend, "", "in_minutes out_minutes")
            for n in blend.values():
                number(n, 0, 10080, "Blend minutes")
        except (ValueError, TypeError, KeyError) as err:
            raise ValueError("Rule %s (%s) · %s" % (r["name"], r["id"], err))


def validate(bank):
    fields(bank, "version revision active schedules", "override")
    require(len(json.dumps(bank, allow_nan=False).encode()) <= LIMIT, "Keep Pace under 512 KiB.")
    number(bank["version"], 1, 1, "Version", True)
    number(bank["revision"], 0, 2**53-1, "Revision", True)
    ss = bank["schedules"]
    require(type(ss) is dict and 1 <= len(ss) <= 32 and bank["active"] in ss, "Choose one of up to 32 schedules.")
    for key, s in ss.items():
        identity(key)
        validate_schedule(s)
    o = bank.get("override")
    if o is not None:
        fields(o, "schedule start_at end_at")
        require(number(o["start_at"], 0, 9999999999, "Start") < number(o["end_at"], 0, 9999999999, "End"), "End must follow start.")
        validate_schedule(o["schedule"])
    return bank


def trial_formulas(bank):
    # A missing input can legitimately use the saved fallback. With complete inputs,
    # calculation errors at the start, middle or end should be caught before Apply.
    plans = list(bank["schedules"].values())
    if bank.get("override"):
        plans.append(bank["override"]["schedule"])
    for s in plans:
        if "legacy" in s:
            continue
        for r in [s["base"]]+s["rules"]:
            a = r.get("aim", {})
            if a.get("shape") != "formula":
                continue
            for u in (0, .5, 1):
                inputs = dict(used_pct=100*u, remaining_pct=100*(1-u), ahead_pp=0, even_pct=100*u,
                              since_reset_h=168*u, until_reset_h=168*(1-u), week_progress=u,
                              clock_h=u*23, weekday=1+6*u, block_progress=u, lower_aim_pct=70)
                try:
                    amount(a, inputs, u*WEEK, WEEK)
                except ValueError as exc:
                    raise ValueError("%s · %s · %s" % (s["name"], r.get("name", "Usual pace"), exc))


def selected(bank, at):
    o = bank.get("override")
    if o and o["start_at"] <= at < o["end_at"]:
        return o["schedule"]
    return bank["schedules"][bank["active"]]


def smooth(x):
    x = min(1, max(0, x))
    return x*x*(3-2*x)


@lru_cache(maxsize=8192)
def edge(zone, day, clock):
    civil = datetime.combine(day, datetime.strptime(clock, "%H:%M").time())
    instant = civil.replace(tzinfo=zone, fold=0).timestamp()
    if datetime.fromtimestamp(instant, zone).replace(tzinfo=None) != civil:
        # The clock skipped this endpoint. Find the first real minute after the gap.
        while datetime.fromtimestamp(instant-60, zone).replace(tzinfo=None) > civil:
            instant -= 60
    return instant


def span(w, local, at, reset):
    start, end = reset-WEEK, reset
    for key, value in (("since_reset_hours", (at-start)/3600), ("until_reset_hours", (reset-at)/3600)):
        r = w.get(key, {})
        if not r.get("min", 0) <= value < r.get("max_exclusive", 169):
            return
    since, left = w.get("since_reset_hours", {}), w.get("until_reset_hours", {})
    lo = max(start+3600*since.get("min", 0), reset-3600*left.get("max_exclusive", 168))
    hi = min(start+3600*since.get("max_exclusive", 168), reset-3600*left.get("min", 0))
    day = local.date()
    if "hours" in w or not (since or left) or "dates" in w or "weekdays" in w:
        a, b = w.get("hours", ["00:00", "00:00"])
        zone = local.tzinfo
        if at < edge(zone, day, a):
            day -= timedelta(days=1)
        first, last = edge(zone, day, a), edge(zone, day+timedelta(days=int(b <= a)), b)
        if not first <= at < last or DAYS[day.weekday()] not in w.get("weekdays", DAYS):
            return
        if "dates" in w and not w["dates"][0] <= day.isoformat() <= w["dates"][1]:
            return
        if "hours" in w or not (since or left):
            return first, last, max(first, lo), min(last, hi)
        return lo, hi, max(first, lo), min(last, hi)
    return lo, hi, lo, hi


def amount(a, inputs, elapsed, duration):
    kind = a["shape"]
    if kind == "fixed":
        return a["value"]
    if kind == "week":
        return inputs["even_pct"] + a["offset"]
    if kind == "formula":
        return formula.calculate(formula.parse(a["text"], "op" not in a), inputs, -100 if a.get("op") == "add" else 0)
    if kind == "share":
        if inputs["used_pct"] is None:
            raise ValueError("Share left needs a reading.")
        return inputs["remaining_pct"] * a["fraction"] + (inputs["used_pct"] if a["op"] == "set" else 0)
    if a["basis"] == "week":
        elapsed, duration = inputs["since_reset_h"]*3600, WEEK
    if "step_minutes" in a:
        elapsed -= elapsed % (60*a["step_minutes"])
    if "rate_per_hour" in a:
        return a["start"] + elapsed/3600*a["rate_per_hour"]
    u = min(1, max(0, elapsed / duration))
    pts = a["points"]
    for i, ((x, y), (x2, y2)) in enumerate(zip(pts, pts[1:])):
        if u <= x2:
            q = (u-x)/(x2-x)
            easing = a.get("easing", "straight")
            if (easing[i] if isinstance(easing, list) else easing) == "round":
                q = smooth(q)
            return y+(y2-y)*q


def legacy_at(s, at):
    result = dict(s["legacy"])
    for key, timer in s.get("timers", {}).items():
        if at >= timer["until"]:
            result[key] = timer["then"]
    return result


def evaluate(bank, at, reset, used=None, age=0):
    import weekpace as wp
    require(reset-WEEK <= at < reset, "Choose a time within the reset week.")
    if used is not None:
        number(used, 0, 150, "Reading")
    s = selected(bank, at)
    local = datetime.fromtimestamp(at, ZoneInfo(s["zone"]))
    trace, warnings, errors = [], [], []
    if "legacy" in s:
        raw = legacy_at(s, at)
        mode = raw["mode"]
        b = wp.band(dict(raw, blocks=wp.blocks_of(raw["blocks"])), reset, at, local.tzinfo)
        power = 1
    else:
        mode = s["mode"]
        elapsed = at-(reset-WEEK)
        even = 100*elapsed/WEEK
        ahead = None if used is None else used-even
        inputs = dict(used_pct=used, remaining_pct=None if used is None else max(0, 100-used),
                      ahead_pp=ahead, even_pct=even, since_reset_h=elapsed/3600, until_reset_h=(reset-at)/3600,
                      week_progress=elapsed/WEEK, clock_h=local.hour+local.minute/60+local.second/3600,
                      weekday=local.isoweekday())
        x, width, power, matched = 0, 5, 1, False
        for r in [s["base"], *reversed(s["rules"])]:
            base = "id" not in r
            if not r.get("enabled", True):
                continue
            w = r.get("when", {})
            interval = (reset-WEEK, reset, reset-WEEK, reset) if base else span(w, local, at, reset)
            if not interval:
                continue
            first, last, lo, hi = interval
            if hi <= lo:
                continue
            if "ahead_pp" in w:
                bounds = w["ahead_pp"]
                lower, upper = bounds.get("min", -101), bounds.get("max_exclusive", 151)
                top = 150-even if age > wp.STALE_S else ahead
                if ahead is not None and (ahead >= upper or top < lower):
                    continue
                if ahead is None or ahead < lower or top >= upper:
                    warnings.append(r["name"]+" needs a current reading.")
                    continue
            matched |= not base
            blend = r.get("blend", {})
            weight = 1
            for k, offset in (("in_minutes", at-lo), ("out_minutes", hi-at)):
                if blend.get(k):
                    weight *= smooth(offset/(60*blend[k]))
            old, candidate = x, x
            inputs["block_progress"] = (at-first)/(last-first)
            if not base:
                inputs["lower_aim_pct"] = x
            v = None
            if "aim" in r:
                a = r["aim"]
                try:
                    v = amount(a, inputs, at-first, last-first)
                except ValueError as exc:
                    v = a["fallback"]
                    warnings.append("%s · %s Using %g." % (r.get("name", "Usual pace"), exc, v))
                    if used is not None and a["shape"] == "formula":
                        errors.append(warnings[-1])
                candidate = {"set": v, "add": x+v, "min": min(x, v), "max": max(x, v)}[a.get("op", "set")]
            x += weight*(candidate-x)
            slow = r.get("slowdown", {})
            width += weight*(slow.get("width", width)-width)
            power += weight*(slow.get("power", power)-power)
            trace.append(dict(id=r.get("id", ""), name=r.get("name", "Usual pace"), before=old,
                              candidate=candidate, supplied=v, weight=weight, after=x, width=width, power=power,
                              first=first, last=last))
        aim = max(s["aim_range"][0], min(s["aim_range"][1], x))
        if aim != x:
            trace.append(dict(id="", name="Aim range", before=x, candidate=aim, weight=1, after=aim))
        b = dict(aim=aim, start=max(0, aim-width), limit=min(100, aim+max(2, width/3)) if s.get("stop", True) else None,
                 active=mode == "always" or (mode == "in_blocks" and matched))
    zone = "off" if mode == "off" else "quiet" if not b["active"] else "unknown" if used is None else wp.zone_of(used, b)
    pressure = None
    if used is not None:
        frac = (used-b["start"])/(b["aim"]-b["start"] or 1)
        pressure = round(frac, 2) if "legacy" in s else max(0, min(1, frac))**power
    return dict(b, at=at, zone=zone, pressure=pressure, trace=trace, warnings=warnings, errors=errors,
                revision=bank["revision"], mode=mode, pct=used, name=s["name"])

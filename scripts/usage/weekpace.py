#!/usr/bin/env python3
"""Pressure on the weekly usage meter, so agents ease off instead of hitting a wall.

The owner sets where the fleet should end up (the aim) and how many points before
it the pressure starts (the ramp). Between the two an agent weighs what is left of
its work against the points left and the burn rate, and makes its own call: finish
if it is close, park if it is not. Nothing is blocked. usage5h.py calls this from
its hooks whenever the 5h window has nothing to say.

  weekpace.py status [--json]
  weekpace.py preview [--hours 12] [--at -3] [--set aim=18,ramp=3,mode=always,day_aim=40] [--json]
Guide: ~/.claude/features/usage-weekpace.md
"""
from datetime import datetime, timedelta
import collections
import contextlib
import fcntl
import json
import os
import re
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
LIMITS = os.environ.get("USAGE5H_LIMITS", os.path.join(HOME, ".claude", "widgets", ".limits.json"))
# The statusline appends every reading it sees here, which is the only history of the meter.
HISTORY = os.environ.get("WEEKPACE_HISTORY", os.path.join(HOME, ".claude", "logs", "statusline-ratelimit.log"))

WEEK_S = 7 * 86400
# The weekly meter only rises inside one window, so an old reading is still a floor.
# Past this age it is more likely another account's number than a useful floor.
MAX_AGE_S = 12 * 3600
STALE_S = 1800            # older than this, the text says "at least"
BURN_WINDOW_S = 2 * 3600  # the burn rate is measured over this much history
BURN_MIN_S = 900          # less history than this is not a rate
# The log gains about 230 KB an hour with a busy fleet. A hook reads enough for the burn
# rate on every tool call, so it reads little; the preview reads half a day once a minute.
BURN_TAIL = 800000
PREVIEW_TAIL = 5000000
SLOW_EVERY = (40, 12)     # tool calls between reminders at the start and the end of the ramp
OVER_EVERY, STOP_EVERY = 8, 5
FORMULA = ("start = aim - ramp;  pressure = (meter - start) / ramp;  hard line = aim + max(2, ramp / 3);  "
           "aim today = min(aim, daily step x day of the window) when a daily step is set")
# One stretch of the day: hours, then where it stops, then up to two extras. All extras are optional, so the
# plain "22-8:56" of old still reads the same.
#   22-8:56         stop at 56%            22-8:50>70   rise from 50% to 70% across the stretch
#   22-8:w10        stay 10 above an even week         .../4   ease off over the last 4 points
#   ...@wd          only nights that begin Monday to Friday      ...@2026-12-16   only the one beginning that day
BLOCK = re.compile(r"^(\d{1,2})-(\d{1,2}):(?:(\d{1,3})(?:>(\d{1,3}))?|w(\d{1,2}))(?:/(\d{1,2}))?(?:@(wd|\d{4}-\d\d-\d\d))?$")
Block = collections.namedtuple("Block", "frm to aim end week ease when")
HISTORY_ROW = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\].*rate_7d=(\d+) rate_7d_resets=(\d+)")
HISTORY_SID = re.compile(r" sid=(\S+)")
RESTART_DROP = 5          # one session's own figure falling this far is the week started again


def now():
    """The clock, which the test suite can pin."""
    fixed = os.environ.get("WEEKPACE_NOW")
    return float(fixed) if fixed else time.time()


def week():
    """The weekly meter as the statusline last saw it, or None when the window it
    describes is over or the reading is too old to mean anything."""
    try:
        age = now() - os.path.getmtime(LIMITS)
        with open(LIMITS) as f:
            d = json.load(f)
        pct = int(float(d.get("week", {}).get("pct")))
        reset = int(float(d.get("resets_at_weekly") or 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    if not 0 <= pct <= 150 or not 0 < reset < 9999999999 or reset <= now() or age > MAX_AGE_S:
        return None
    return {"pct": pct, "reset": reset, "age_s": max(age, 0)}


class Climb:
    """The meter of one weekly window out of what many sessions report, line by line, oldest first. A frozen
    session reports low, so the highest reading so far is the meter, until the week is started again early under
    the same reset time. One session's own figure falling shows that, and a figure repeated from before it is
    then one that was never read since."""

    def __init__(self):
        self.top, self.own, self.restarted = 0, {}, False

    def read(self, line, pct):
        m = HISTORY_SID.search(line)
        sid = m and m.group(1)
        before = self.own.get(sid)
        self.own[sid] = pct
        if sid and before is not None and min(before, self.top) - pct >= RESTART_DROP:
            self.top, self.restarted = pct, True
        elif pct > self.top and not (self.restarted and pct == before):
            self.top = pct
        return self.top


def history(reset, tail=BURN_TAIL):
    """The meter's readings inside this weekly window, oldest first, as (time, percent)."""
    rows = []
    try:
        with open(HISTORY, "rb") as f:
            f.seek(0, 2)
            f.seek(max(f.tell() - tail, 0))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return rows
    meter = Climb()
    for line in text.splitlines():
        m = HISTORY_ROW.match(line)
        if not m or int(m.group(3)) != reset:
            continue
        try:
            ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if ts > now():
            continue
        rows.append((ts, meter.read(line, int(m.group(2)))))
    return rows


def burn(rows, pct):
    """Points an hour the whole fleet is using, from the last two hours of readings,
    or None when there is too little history to call it a rate. A week started again counts from there."""
    fell = [i for i in range(1, len(rows)) if rows[i][1] < rows[i - 1][1]]
    rows = rows[fell[-1]:] if fell else rows
    past = [(ts, p) for ts, p in rows if now() - ts <= BURN_WINDOW_S]
    if not past or now() - past[0][0] < BURN_MIN_S:
        return None
    return max(pct - past[0][1], 0) * 3600.0 / (now() - past[0][0])


def blocks_of(text):
    """The owner's stretches of the day, each with its own aim, from "22-8:56,9-14:64".
    A stretch may run past midnight. A part that does not read is left out."""
    found = [BLOCK.match(part.strip()) for part in str(text or "").replace("+", ",").split(",")]
    rows = [Block(*[int(x) if x and x.isdigit() else x for x in m.groups()]) for m in found if m]
    return [r for r in rows if r.frm < 24 and r.to < 24 and (r.week is not None or 0 < r.aim <= 100) and not (r.end and r.end > 100)]


def begins(b, at, zone=None):
    """When the stretch covering this moment began, or None when the block does not cover it."""
    if zone:
        t = datetime.fromtimestamp(at, zone)
        if not in_hours(b.frm, b.to, t.hour):
            return None
        start = (t-timedelta(days=int(t.hour < b.frm))).replace(hour=b.frm, minute=0, second=0, microsecond=0, fold=0)
        if b.when == "wd" and start.weekday() > 4 or b.when and b.when not in ("wd", start.date().isoformat()):
            return None
        return start.timestamp()
    t = time.localtime(at)
    if not in_hours(b.frm, b.to, t.tm_hour):
        return None
    late = b.frm > t.tm_hour or (b.frm == b.to and t.tm_hour < b.frm)      # it began the evening before
    start = time.mktime((t.tm_year, t.tm_mon, t.tm_mday - (1 if late else 0), b.frm, 0, 0, 0, 0, -1))
    day = time.localtime(start)
    if b.when == "wd" and day.tm_wday > 4 or b.when and b.when != "wd" and b.when != time.strftime("%Y-%m-%d", day):
        return None
    return start


def ceiling(b, reset, at, zone=None):
    """Where one block stops at a moment: flat, rising through its hours, or a set distance above an even week."""
    if b.week is not None:
        return min(100.0, 100.0 * (at - (reset - WEEK_S)) / WEEK_S + b.week)
    if b.end is None:
        return b.aim
    length = ((b.to - b.frm) % 24 or 24) * 3600.0
    return b.aim + (b.end - b.aim) * min(1.0, max(0.0, (at - begins(b, at, zone)) / length))


def block_words(b):
    stop = "%d%%" % b.aim if b.week is None and b.end is None else "%d%% rising to %d%%" % (b.aim, b.end) if b.week is None else "an even week plus %d" % b.week
    return "%02d:00 to %02d:00 by %s%s" % (b.frm, b.to, stop, "" if not b.when else ", weeknights" if b.when == "wd" else ", %s only" % b.when)


def settings(pol_get, pol_int):
    return {"mode": pol_get("ops.weekpace", "off"),
            "aim": pol_int("ops.weekpace_aim_pct", 70),
            "ramp": max(pol_int("ops.weekpace_ramp_pct", 5), 1),
            "daily": pol_int("ops.weekpace_daily_pct", 0),
            "day_aim": pol_int("ops.weekpace_day_aim_pct", 0),
            "from": pol_int("ops.weekpace_from_hour", 22),
            "to": pol_int("ops.weekpace_to_hour", 8),
            "blocks": blocks_of(pol_get("ops.weekpace_blocks", ""))}


def in_hours(frm, to, hour):
    """Is this hour inside the window? The window may run past midnight; equal ends mean all day."""
    if frm == to:
        return True
    return frm <= hour < to if frm < to else hour >= frm or hour < to


def day_of_window(reset, at):
    """Which day of the weekly window a moment falls on, 1 to 7."""
    return min(7, max(1, int((at - (reset - WEEK_S)) // 86400) + 1))


def band(s, reset, at, zone=None):
    """The three marks on the meter at one moment: where pressure starts, where the
    owner wants the fleet to end up, and the line it should not cross. The hours outside
    the overnight window can have an aim of their own; with none, only "always" covers them.
    Once the owner has drawn blocks, those say which hours count and for how much. A block stands on its own:
    neither the daily rise nor the usual number holds it down, so setting one never means raising another."""
    hour, ramp, own = (datetime.fromtimestamp(at, zone).hour if zone else time.localtime(at).tm_hour), s["ramp"], None
    if s.get("blocks"):
        # a block for one date lies over weeknights, and weeknights over every night
        own = min((b for b in s["blocks"] if begins(b, at, zone) is not None), key=lambda b: 2 if not b.when else 1 if b.when == "wd" else 0, default=None)
        covered, aim = own is not None, ceiling(own, reset, at, zone) if own else s["aim"]
        ramp = own.ease if own and own.ease else ramp
    else:
        night = in_hours(s["from"], s["to"], hour)
        by_day = not night and s.get("day_aim", 0) > 0
        covered, aim = night or by_day, s["day_aim"] if by_day else s["aim"]
    if s["daily"] > 0 and not own:
        aim = min(aim, s["daily"] * day_of_window(reset, at))
    aim = round(aim, 1) if isinstance(aim, float) else aim
    return {"start": round(max(aim - ramp, 0), 1), "aim": aim, "limit": round(aim + max(2.0, ramp / 3.0), 1),
            "active": s["mode"] == "always" or (s["mode"] == "overnight" and covered)}


def zone_of(pct, b):
    return "stop" if b["limit"] is not None and pct >= b["limit"] else "over" if pct >= b["aim"] else "slow" if pct >= b["start"] else "ok"


def pace(pol_get, pol_int):
    """Where the meter stands against the band right now: off, quiet (outside the
    hours), unknown, ok, slow, over or stop, with the pressure and the burn rate.
    Watch the week is the one switch for everything the weekly meter makes agents do, so with it off this is off."""
    if pol_get("ops.usage_watch_7d", "on") == "off":
        return dict(zone="off", mode="off", watched=False)
    import pace_store
    import pace_rules
    at = now()
    bank, warning = pace_store.resolve("UTC", at, hook=True)
    if bank:
        w = week()
        selected = pace_rules.selected(bank, at)
        if not w or w["reset"]-WEEK_S > at:
            mode = pace_rules.legacy_at(selected, at)["mode"] if "legacy" in selected else selected["mode"]
            return dict(zone="off" if mode == "off" else "unknown", mode=mode, warning=warning, revision=bank["revision"])
        p = pace_rules.evaluate(bank, at, w["reset"], w["pct"], w["age_s"])
        p.update(w, burn=burn(history(w["reset"]), w["pct"]) if p["active"] else None,
                 day=day_of_window(w["reset"], at), warning=warning)
        return p
    s = settings(pol_get, pol_int)
    if s["mode"] not in ("overnight", "always"):
        return dict(s, zone="off")
    w = week()
    if w is None:
        return dict(s, zone="unknown")
    b = band(s, w["reset"], now())
    if not b["active"]:
        return dict(s, zone="quiet")
    rate = burn(history(w["reset"]), w["pct"])
    return dict(s, zone=zone_of(w["pct"], b), pressure=round((w["pct"] - b["start"]) / float(b["aim"] - b["start"] or 1), 2),
                burn=rate, day=day_of_window(w["reset"], now()), **dict(b, **w))


def fmt_left(reset):
    s = int(reset - now())
    return "%dd %dh" % (s // 86400, (s % 86400) // 3600)


def fmt_hours(h):
    return "%dh %02dm" % (int(h), int(round((h - int(h)) * 60)) % 60) if h >= 1 else "%d min" % max(int(round(h * 60)), 1)


def num(x):
    return ("%.1f" % x).rstrip("0").rstrip(".")


# An armed goal is checked by Claude Code itself, which knows nothing of the pace and may send the
# session back once. Saying the same line again, with no work in between, is how it stays stopped.
PAUSE = (" If a /goal is armed and unmet, end with \"Paused by the weekly pace at %d%%\" and the list of what is left; "
         "if you are sent back to it, repeat that line and do no work.")


def text(p, subagent):
    meter = "%s%d%%" % ("at least " if p["age_s"] > STALE_S else "", p["pct"])
    head = ("The weekly usage meter is at %s (resets in %s). The owner wants agents to ease off from %s%% and be "
            "done by %s%%; %s%% is the line not to cross." % (meter, fmt_left(p["reset"]), num(p["start"]),
                                                             num(p["aim"]), num(p["limit"] or 0)))
    if p["limit"] is None:
        head = head.split(";")[0] + ". The stop line is off."
    if p.get("warning"):
        head += " " + p["warning"]
    if subagent:
        return ("[weekly-pace · %s] %s You are a subagent: finish your scoped deliverable with the fewest further "
                "calls, write its output and return. Start no new fan-out." % (p["zone"], head))
    if p["zone"] == "slow":
        left = p["aim"] - p["pct"]
        rate = ""
        if p["burn"]:
            rate = (" All agents together are using about %s points an hour, so that is roughly %s at this pace."
                    % (num(p["burn"]), fmt_hours(left / p["burn"])))
        # Four agents each told "finish your milestone" spend it four times over, so each hears its part.
        agents = p.get("agents") or 1
        if agents > 1:
            share = left / float(agents)
            rate += " %d agents are live, so your share is about %s point%s%s" % (
                agents, num(round(share, 1)), "" if share == 1 else "s",
                ": finish the step you are in and stop there." if share < 1 else ".")
        return ("[weekly-pace · slow down, pressure %d%%] %s %s point%s left before %s%%.%s Weigh what is left of the "
                "milestone you are in against that. If you can land it inside those points (a few edits and a PR is "
                "worth finishing), finish it on priority and drop anything optional. If it needs more, finish the "
                "step you are in, leave the rest on the Task list and end the turn. Start no new milestone and no "
                "fan-out this one does not need. This is pressure, not a wall: make the call yourself and say it in "
                "one line." % (int(round(p["pressure"] * 100)), head, num(left), " is" if left == 1 else "s are",
                               num(p["aim"]), rate))
    if p["zone"] == "over":
        return ("[weekly-pace · over the aim] %s You are past the aim. Carry on only if you are a few steps from "
                "done, about a point of work; say what those steps are and do just them. Otherwise stop at the next "
                "safe point, leave the rest on the Task list with enough detail to pick up, and end the turn with "
                "one line. Start nothing new.%s" % (head, PAUSE % p["pct"]))
    return ("[weekly-pace · stop] %s You are past that line. Stop at the next safe point: save or commit what is "
            "done, leave the rest on the Task list, and end the turn with one line. Start nothing new, even inside "
            "the current milestone.%s" % (head, PAUSE % p["pct"]))


def every(p):
    """Tool calls between reminders: sparse where the ramp begins, frequent near the aim."""
    if p["zone"] == "slow":
        a, b = SLOW_EVERY
        return int(round(a - (a - b) * min(max(p["pressure"], 0), 1)))
    return OVER_EVERY if p["zone"] == "over" else STOP_EVERY


def _path(state_dir, sid):
    return os.path.join(state_dir, "weekpace", "%s.json" % (sid or "unknown")[:36])


@contextlib.contextmanager
def _state(state_dir, sid):
    """One session's counters, held for a read-modify-write: subagents fire hooks on it in parallel."""
    path = _path(state_dir, sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(path) as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        try:
            yield st
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
            with os.fdopen(fd, "w") as f:
                json.dump(st, f)
            os.replace(tmp, path)
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def nudge(inp, pol_get, pol_int, state_dir):
    """The line an agent should hear after this tool call, or None. It speaks on
    entering a zone, then more often the higher the pressure."""
    p = pace(pol_get, pol_int)
    if p["zone"] not in ("slow", "over", "stop"):
        return None, p
    sid = inp.get("session_id") or "unknown"
    agent = inp.get("agent_id") or ""
    key = "%s:%s" % (p["reset"], agent or "main")
    with _state(state_dir, sid) as st:
        # Only this window's counters are kept, so the file never grows.
        seen = {k: v for k, v in st.get("seen", {}).items() if k.startswith("%s:" % p["reset"])}
        rec = seen.get(key, {"zone": "ok", "calls": 0})
        rec["calls"] += 1
        fire = rec["zone"] != p["zone"] or rec["calls"] >= every(p)
        if fire:
            rec["calls"] = 0
        rec["zone"] = p["zone"]
        seen[key] = rec
        st["seen"] = seen
    if not fire:
        return None, p
    if p["zone"] == "slow" and not agent:
        import usage5h
        p["agents"] = usage5h.live_agents()
    return text(p, bool(agent)), p


def bounce(inp, pol_get, pol_int, state_dir):
    """Past the aim, the first new subagent dispatch is turned back once with the
    reason; sending it again goes through."""
    p = pace(pol_get, pol_int)
    if p.get("warning") or p["zone"] not in ("over", "stop"):
        return None, p
    sid = inp.get("session_id") or "unknown"
    with _state(state_dir, sid) as st:
        if st.get("bumped") == p["reset"]:
            return None, p
        st["bumped"] = p["reset"]
    return ("The weekly usage meter is at %d%%, past the %s%% the owner aimed for. New subagent work should wait. If "
            "this dispatch is one of the last few steps to finish what is in flight, send it again unchanged and it "
            "will go through; otherwise leave it on the Task list." % (p["pct"], num(p["aim"]))), p


def preview(pol_get, pol_int, hours=12, trial=None):
    """The band and the meter hour by hour, from some hours back to some hours ahead.
    Past hours carry what the meter read; future ones carry where the burn rate puts it.
    `trial` swaps in settings to try, so a panel can draw values before they are saved."""
    trial = trial or {}
    if not trial:
        import pace_store
        import pace_rules
        at = now()
        bank, warning = pace_store.resolve("UTC", at, hook=True)
        if bank:
            w = week()
            out = dict(settings=dict(mode=pace_rules.selected(bank, at).get("mode", "imported")),
                       formula="Weekly rules", now=at, meter=w and w["pct"], burn=None,
                       revision=bank["revision"], warning=warning, hours=[])
            if not w:
                return out
            readings = history(w["reset"], PREVIEW_TAIL)
            rate = burn(readings, w["pct"])
            out.update(reset=w["reset"], burn=rate)
            for h in range(-hours, hours+1):
                ts = at+h*3600
                if not w["reset"]-WEEK_S <= ts < w["reset"]:
                    continue
                pct = w["pct"]
                if h < 0:
                    pct = next((v for t, v in reversed(readings) if 0 <= ts-t <= STALE_S), None)
                elif h > 0:
                    pct = min(100, pct+rate*h) if rate is not None else None
                row = pace_rules.evaluate(bank, ts, w["reset"], pct, w["age_s"] if h >= 0 else 0)
                local = datetime.fromtimestamp(ts, pace_rules.ZoneInfo(pace_rules.selected(bank, ts)["zone"]))
                row.update(offset=h, clock=local.strftime("%a %H:%M"), hod=local.hour,
                           day=day_of_window(w["reset"], ts), projected=h>0)
                out["hours"].append(row)
            return out
    # A caller that hands over every setting needs no policy read, which keeps a panel's draw quick.
    full = all(k in trial for k in ("mode", "aim", "ramp", "daily", "from", "to"))
    s = dict({} if full else settings(pol_get, pol_int), **trial)
    s["ramp"] = max(s["ramp"], 1)
    w = week()
    out = {"settings": s, "formula": FORMULA, "now": int(now()), "meter": w and w["pct"], "burn": None, "hours": []}
    if w is None:
        return out
    rows = history(w["reset"], PREVIEW_TAIL)
    rate = burn(rows, w["pct"])
    out.update(burn=rate, reset=w["reset"])
    for h in range(-hours, hours + 1):
        at = now() + h * 3600
        b = band(s, w["reset"], at)
        if h < 0:
            seen = [p for ts, p in rows if ts <= at]
            pct = seen[-1] if seen else None
        else:
            pct = w["pct"] if h == 0 or rate is None else min(w["pct"] + rate * h, 100)
        zone = "off" if s["mode"] == "off" else "quiet" if not b["active"] else "unknown" if pct is None else zone_of(pct, b)
        out["hours"].append(dict(b, offset=h, at=int(at), clock=time.strftime("%a %H:%M", time.localtime(at)),
                                 hod=time.localtime(at).tm_hour, day=day_of_window(w["reset"], at),
                                 pct=None if pct is None else round(pct, 1), projected=h > 0, zone=zone,
                                 pressure=None if pct is None else round((pct - b["start"]) / float(b["aim"] - b["start"] or 1), 2)))
    return out


def draw(row, width=50):
    """One hour as a strip of the meter from 0 to 100: the ramp shaded, the aim and
    the hard line marked, and the meter drawn over them."""
    cells = [" "] * (width + 1)
    spot = lambda v: min(int(round(v * width / 100.0)), width)
    for i in range(spot(row["start"]), spot(row["aim"])):
        cells[i] = "░"
    cells[spot(row["aim"])] = "┃"
    if row["active"] and row["limit"] is not None:
        cells[spot(row["limit"])] = "╏"
    if row["pct"] is not None:
        cells[spot(row["pct"])] = "○" if row["projected"] else "●"
    return "".join(cells)


def main(argv):
    if argv and argv[0] in ("batch", "load", "replay"):
        import pace_preview
        return pace_preview.main(argv)
    import usage5h
    cmd = argv[0] if argv and not argv[0].startswith("-") else "status"
    if cmd == "preview":
        hours = int(argv[argv.index("--hours") + 1]) if "--hours" in argv else 12
        trial = {}
        if "--set" in argv:   # --set mode=always,aim=18,ramp=3,daily=0,from=22,to=8
            for pair in argv[argv.index("--set") + 1].split(","):
                k, _, val = pair.partition("=")
                if k in ("mode", "aim", "ramp", "daily", "from", "to", "day_aim") and val:
                    trial[k] = val if k == "mode" else int(float(val))
                elif k == "blocks":   # blocks=22-8:56+9-14:64
                    trial[k] = blocks_of(val)
        v = preview(usage5h.pol_get, usage5h.pol_int, hours, trial)
        if "--json" in argv:
            print(json.dumps(v))
            return 0
        s = v["settings"]
        if "revision" in v:
            print("Pace revision %d · %s" % (v["revision"], v["warning"] or s["mode"]))
        else:
            print("weekly pace: %s, aim %d%%, ramp %d, daily step %d, hours %02d to %02d" % (
                s["mode"], s["aim"], s["ramp"], s["daily"], s["from"], s["to"]))
        print(v["formula"])
        print("meter %s%%, fleet burn %s points an hour" % (v["meter"], num(v["burn"]) if v["burn"] else "unknown"))
        only = int(argv[argv.index("--at") + 1]) if "--at" in argv else None
        print("  ░ ramp   ┃ aim   ╏ hard line   ● meter read   ○ meter projected")
        for r in v["hours"]:
            if only is not None and r["offset"] != only:
                continue
            print("%s%+3dh %s |%s| %5s%%  %s" % (">" if r["offset"] == 0 else " ", r["offset"], r["clock"], draw(r),
                                                "?" if r["pct"] is None else num(r["pct"]), r["zone"]))
        return 0
    p = pace(usage5h.pol_get, usage5h.pol_int)
    if "--json" in argv:
        print(json.dumps(p))
        return 0
    if p.get("watched") is False:
        print("Off with Watch the week")
        return 0
    if "revision" in p:
        print("Pace revision %d · %s · %s" % (p["revision"], p["mode"], p["zone"]))
        if p.get("warning"):
            print(p["warning"])
        if "aim" in p:
            print("Slows at %g · Aim %g · Stop %s" % (p["start"], p["aim"], p["limit"] if p["limit"] is not None else "off"))
        return 0
    drawn = ", ".join(block_words(b) for b in p.get("blocks") or [])
    hours = drawn if drawn and p["mode"] == "overnight" else "all day" if p["mode"] != "overnight" or p.get("day_aim", 0) > 0 else "%02d:00 to %02d:00" % (p["from"], p["to"])
    print("weekly pace: %s (%s), zone %s" % (p["mode"], hours, p["zone"]))
    if "limit" in p:
        step = ", daily step %d up to %d" % (p["daily"], p["aim"]) if p["daily"] > 0 else ""
        own = ", daytime aim %d" % p["day_aim"] if p["day_aim"] > 0 else ""
        print("  ease off from %s%%, done by %s%%, hard line %s%% (day %d of 7%s%s)" % (
            num(p["start"]), num(p["aim"]), num(p["limit"]), p["day"], step, own))
        print("  meter %d%%, pressure %d%%, seen %d min ago, resets in %s, fleet burn %s points an hour" % (
            p["pct"], max(int(round(p["pressure"] * 100)), 0), p["age_s"] // 60, fmt_left(p["reset"]),
            num(p["burn"]) if p["burn"] else "unknown"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

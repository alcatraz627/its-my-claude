#!/usr/bin/env python3
"""Checks for the weekly pace pressure, run through usage5h.py's hooks the way Claude Code
calls them, against a throwaway policy store, limits file, meter history and a pinned clock.

Not modelled: the statusline that writes the limits file and the history, and whether an
agent obeys the text."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(HERE, "usage5h.py")
PACE = os.path.join(HERE, "weekpace.py")
POL = os.path.join(HERE, "..", "pol", "pol.sh")
REGISTRY = os.path.join(HERE, "../../policy/registry.json")
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)[:400]))
    if not cond:
        fails.append(name)


def at(hour, minute=0):
    return time.mktime((2026, 12, 16, hour, minute, 0, 0, 0, -1))


class Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="weekpace-test-")
        local = os.path.join(self.root, ".claude/scripts/pol")
        os.makedirs(local)
        os.symlink(os.path.abspath(POL), os.path.join(local, "pol.sh"))
        self.limits = os.path.join(self.root, "limits.json")
        self.history = os.path.join(self.root, "history.log")
        self.dir = os.path.join(self.root, "state")
        self.pol = os.path.join(self.root, "policy")
        self.turn = os.path.join(self.root, "turn")
        os.makedirs(self.pol)
        os.makedirs(self.turn)
        shutil.copy(REGISTRY, os.path.join(self.pol, "registry.json"))
        self.now = at(23, 30)
        self.reset = 0

    def env(self):
        return dict(os.environ, HOME=self.root, POL_NOW=str(int(self.now)), USAGE5H_LIMITS=self.limits, USAGE5H_DIR=self.dir, USAGE5H_TURN_STATE=self.turn,
                    POL_ROOT=self.pol, WEEKPACE_NOW=str(self.now), WEEKPACE_HISTORY=self.history)

    def policy(self, **kv):
        for k, v in kv.items():
            key = "ops.weekpace" if k == "mode" else "ops.weekpace_" + k
            r = subprocess.run(["bash", POL, "set", key, str(v), "--global"], capture_output=True, text=True, env=self.env())
            assert r.returncode == 0, "pol set %s=%s: %s" % (key, v, r.stderr)
        # usage5h caches policy reads for a few minutes.
        cache = os.path.join(self.dir, "pol-cache.json")
        if os.path.exists(cache):
            os.remove(cache)

    def week(self, pct, reset_in_days=6.8, age_s=0, five_hour=None, past=()):
        """Set the meter. `past` is (hours ago, percent) readings the statusline logged earlier."""
        self.reset = int(self.now + reset_in_days * 86400)
        d = {"week": {"pct": pct}, "resets_at_weekly": str(self.reset)}
        if five_hour is not None:
            d["5h"] = {"pct": five_hour}
            d["resets_at"] = str(int(time.time() + 200 * 60))
        with open(self.limits, "w") as f:
            json.dump(d, f)
        # The pinned clock is a day ahead of the real one, so the 5h reader sees this file as fresh too.
        stamp = time.time() if five_hour is not None else self.now - age_s
        os.utime(self.limits, (stamp, stamp))
        with open(self.history, "w") as f:
            for hours_ago, p in past:
                stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now - hours_ago * 3600))
                f.write("[%s] sid=x | rate_5h='' rate_5h_resets='' | rate_7d=%d rate_7d_resets=%d\n" % (stamp, p, self.reset))

    def run(self, script, args, stdin=None):
        r = subprocess.run([sys.executable, script] + args, input=json.dumps(stdin) if stdin is not None else None,
                           capture_output=True, text=True, env=self.env(), timeout=30)
        return r.stdout.strip() + r.stderr.strip()

    def post(self, sid, **kw):
        out = self.run(HOOKS, ["hook-post"], dict({"session_id": sid}, **kw))
        try:
            return json.loads(out)["hookSpecificOutput"]["additionalContext"]
        except (ValueError, KeyError, TypeError):
            return out

    def pre_agent(self, sid):
        return self.run(HOOKS, ["hook-pre-agent"], {"session_id": sid})


e = Env()

# off by default: nothing is said however full the week is
e.week(95)
check("off says nothing at 95%", e.post("s-off") == "")
check("off bounces no dispatch", e.pre_agent("s-off") == "")

# the owner's own case: ease off from 15, done by 18, never 20
e.policy(mode="always", aim_pct=18, ramp_pct=3)
e.week(14)
check("below the ramp is quiet", e.post("s1") == "")
e.week(16, past=((2.0, 12), (1.0, 14)))
out = e.post("s1")
check("on the ramp the text carries all three marks", "ease off from 15%" in out and "done by 18%" in out
      and "20% is the line not to cross" in out, out)
check("and the pressure, the points left and the fleet burn", "pressure 33%" in out and "2 points are left" in out
      and "2 points an hour" in out and "1h 00m" in out, out)
check("and leaves the call to the agent", "worth finishing" in out and "pressure, not a wall" in out, out)
check("the ramp bounces no dispatch", e.pre_agent("s1") == "")
check("it does not repeat on the next call", e.post("s1") == "")
quiet = [e.post("s1") for _ in range(29)]       # 40 - 28 x 0.33 = 31 calls between reminders
check("at a third of the ramp it stays quiet for 30 calls", all(q == "" for q in quiet), [q for q in quiet if q][:1])
check("and repeats on the 31st", "slow down" in e.post("s1"))
e.week(17)
[e.post("s-near") for _ in range(1)]
near = [e.post("s-near") for _ in range(21)]    # 40 - 28 x 0.67 = 21
check("nearer the aim it repeats sooner", near[-1] != "" and all(q == "" for q in near[:-1]), near[-1])
check("with no history it gives no rate", "points an hour" not in e.post("s-norate"))
e.week(18)
out = e.post("s1")
check("past the aim it says how to pause under an armed goal", "Paused by the weekly pace at 18%" in out and "do no work" in out, out)
check("at the aim it asks for the last few steps or a stop", "over the aim" in out and "a few steps from" in out, out)
sub = e.post("s1", agent_id="agent-x")
check("a subagent hears its own scoped line", "You are a subagent" in sub and "Task list" not in sub, sub)
e.week(19)
check("19 is past the aim and short of the line", e.post("s1") == "")
e.week(20)
check("at the line it says stop", "· stop]" in e.post("s1"))

# several agents on the ramp share what is left: 2 points between 4 live sessions
e.week(16)
beats = [os.path.join(e.turn, "heartbeat-share%d" % i) for i in range(4)]
for path in beats:
    open(path, "w").close()
    os.utime(path, (time.time(), time.time()))
out = e.post("s-share")
check("each live agent hears its share of the points left", "4 agents are live" in out and "share is about 0.5 points" in out
      and "stop there" in out, out)
for path in beats:
    os.remove(path)
e.week(20)

# dispatch bump past the aim: once per session, and one session's bump is not another's
check("first dispatch past the aim is turned back", '"deny"' in e.pre_agent("s1"))
check("sent again, it goes through", e.pre_agent("s1") == "")
check("a second session still gets its own bump", '"deny"' in e.pre_agent("s2"))

# a wider band gives more room past the aim: 30 to 40, hard line 43.3
e.policy(aim_pct=40, ramp_pct=10)
for pct, want in ((29, ""), (33, "slow down"), (41, "over the aim"), (43, "over the aim"), (44, "· stop]")):
    e.week(pct)
    out = e.post("s-wide-%d" % pct)
    check("30 to 40: %d reads %s" % (pct, want or "quiet"), (want in out) if want else out == "", out)

# overnight: only inside the hours, across midnight
e.policy(mode="overnight", from_hour=22, to_hour=8)
for hour, loud in ((14, False), (21, False), (22, True), (2, True), (7, True), (8, False)):
    e.now = at(hour)
    e.week(35)
    said = e.post("s-h%d" % hour) != ""
    check("overnight at %02d:00 is %s" % (hour, "heard" if loud else "quiet"), said == loud)
e.now = at(23, 30)

# a daily step moves the aim with the day of the window and stops at the pace aim
e.policy(mode="always", aim_pct=40, ramp_pct=3, daily_pct=6)
e.week(5, reset_in_days=6.5)        # day 1: aim 6, ramp from 3
out = e.post("s-d1")
check("day 1 aims at 6", "done by 6%" in out and "ease off from 3%" in out, out)
e.week(20, reset_in_days=3.5)       # day 4: aim 24, ramp from 21
check("day 4 at 20 is below a 24 aim", e.post("s-d4") == "")
e.week(39, reset_in_days=0.5)       # day 7: 42 capped at 40
check("day 7 never passes the pace aim", "done by 40%" in e.post("s-d7"))
e.policy(daily_pct=0, aim_pct=18, ramp_pct=3)

# what the reading can and cannot say
e.week(80, reset_in_days=-0.1)
check("a window that has reset says nothing", e.post("s-r") == "")
e.week(17, age_s=3 * 3600)
check("an hours-old reading is a floor, and says so", "at least 17%" in e.post("s-old"))
e.week(17, age_s=13 * 3600)
check("a reading older than half a day says nothing", e.post("s-older") == "")
with open(e.limits, "w") as f:
    f.write("{not json")
check("an unreadable limits file says nothing", e.post("s-bad") == "")

# the 5h window speaks first; the weekly pressure takes the next call
e.week(17, five_hour=85)
first = e.post("s-both")
second = e.post("s-both")
check("5h amber is heard first", "5h-usage" in first and "weekly-pace" not in first, first)
check("the weekly pressure follows on the next call", "weekly-pace" in second, second)

# status and the preview, with no flags and as data
e.week(16, past=((6.0, 9), (2.0, 12), (1.0, 14)))
out = e.run(PACE, ["status"])
check("status names the zone, the band and the meter", "zone slow" in out and "ease off from 15%" in out
      and "hard line 20%" in out and "meter 16%" in out, out)
v = json.loads(e.run(PACE, ["preview", "--json"]))
by = {h["offset"]: h for h in v["hours"]}
check("the preview spans 12 hours each way", sorted(by) == list(range(-12, 13)), sorted(by))
check("a past hour carries what the meter read", by[-2]["pct"] == 12 and by[-4]["pct"] == 9 and not by[-2]["projected"], by[-2])
check("an hour before any reading has no meter", by[-12]["pct"] is None, by[-12])
check("a future hour carries the burn rate's projection", by[2]["pct"] == 20.0 and by[2]["projected"]
      and by[2]["zone"] == "stop", by[2])
check("the preview carries the formula", "pressure = (meter - start) / ramp" in v["formula"], v["formula"])
out = e.run(PACE, ["preview"])
check("the drawn preview marks now and shows the legend", "\n>" in out and "┃ aim" in out and "+12h" in out, out[:300])
e.policy(mode="overnight")
v = json.loads(e.run(PACE, ["preview", "--json"]))
by = {h["offset"]: h for h in v["hours"]}
check("overnight shows the daytime hours as quiet", by[0]["zone"] != "quiet" and by[12]["zone"] == "quiet", (by[0], by[12]))

# a Done by of its own for the hours outside the overnight window
e.policy(day_aim_pct=85, daily_pct=0)
night_aim = by[0]["aim"]
by = {h["offset"]: h for h in json.loads(e.run(PACE, ["preview", "--json"]))["hours"]}
check("a daytime aim covers the day and leaves the night alone", by[12]["aim"] == 85 and by[12]["active"]
      and by[0]["aim"] == night_aim, (by[0], by[12]))
e.now = at(13)
e.week(84)
check("the daytime aim is what an agent hears by day", "done by 85%" in e.post("day1"))
e.policy(day_aim_pct=0)
check("with no daytime aim the day is left alone", e.post("day2") == "")
e.policy(mode="always", day_aim_pct=40, daily_pct=10)
check("the daily step still caps the daytime aim", "done by 10%" in e.post("day3"), e.post("day3"))

# blocks the owner drew: each stretch of the day has its own aim, and the hours between have none
e.policy(mode="overnight", day_aim_pct=40, daily_pct=0, aim_pct=90, blocks="22-8:56,9-14:64")
for hour, aim in ((23, 56), (3, 56), (8, None), (10, 64), (14, None), (18, None)):
    e.now = at(hour, 5)
    e.week(80)
    out = e.post("blocks-%d" % hour)
    check("a block at %02d:00 is %s" % (hour, "done by %d%%" % aim if aim else "left alone"),
          ("done by %d%%" % aim in out) if aim else out == "", out)
check("status names the blocks", "22:00 to 08:00 by 56%" in e.run(PACE, ["status"]), e.run(PACE, ["status"]))
e.policy(mode="always")
e.week(95)
check("Always covers the hours between blocks with the usual number", "done by 90%" in e.post("between"), e.post("between"))
e.policy(daily_pct=10)
check("the daily step caps the hours between blocks", "done by 10%" in e.post("capped"))
by = {h["offset"]: h for h in json.loads(e.run(PACE, ["preview", "--json", "--set", "blocks=18-19:33+19-20:44"]))["hours"]}
check("a panel can try blocks before they are saved", by[0]["aim"] in (33, 44) or not by[0]["active"] and len(by) == 25, by[0])

# the extras a block can carry, at moments whose answer is known
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("wp", PACE)
wp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wp)


def when(text):
    return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M"))


def stop(blocks, moment, **kw):
    b = wp.band(dict({"mode": "overnight", "aim": 70, "ramp": 5, "daily": 0, "day_aim": 0, "from": 22, "to": 8}, blocks=wp.blocks_of(blocks), **kw),
                when("2026-12-21 22:30"), when(moment))
    return (b["start"], b["aim"], b["limit"]) if b["active"] else None


check("a rising block climbs evenly, past midnight too", [stop("22-2:50>70", "2026-12-16 " + c)[1] for c in ("22:00", "23:00")] + [stop("22-2:50>70", "2026-12-17 01:00")[1]] == [50, 55, 65],
      stop("22-2:50>70", "2026-12-17 01:00"))
check("a block that follows the week sits above an even one", stop("9-17:w10", "2026-12-18 10:30")[1] == 60.0, stop("9-17:w10", "2026-12-18 10:30"))
check("and never asks for more than the whole week", stop("9-23:w40", "2026-12-21 12:00")[1] == 100.0)
check("a block's own easing is used, and only there", stop("9-12:60/2,13-15:60", "2026-12-16 10:00")[0] == 58 and stop("9-12:60/2,13-15:60", "2026-12-16 14:00")[0] == 55)
check("a block is not held down by the daily rise", stop("9-12:95", "2026-12-16 10:00", daily=25)[1] == 95)
check("a dated block covers the night it begins and no other", [bool(stop("22-8:60@2026-12-16", m)) for m in ("2026-12-16 23:00", "2026-12-17 07:00", "2026-12-17 23:00", "2026-12-16 07:00")] == [True, True, False, False])
check("weeknights go by the day they begin", [bool(stop("22-8:60@wd", m)) for m in ("2026-12-18 23:00", "2026-12-19 07:00", "2026-12-19 23:00", "2026-12-21 07:00")] == [True, True, False, False])
check("a date that is over leaves the next block in charge", stop("18-23:65@2026-12-16,18-23:90", "2026-12-17 19:00")[1] == 90)
check("a block for one night lies over the nightly one, wherever it is written", [stop("18-23:90,18-23:65@2026-12-16", "2026-12-%d 19:00" % d)[1] for d in (16, 17)] == [65, 90])
check("the old plain form reads as before", stop("23-11:95", "2026-12-17 09:00") == (90, 95, 97.0), stop("23-11:95", "2026-12-17 09:00"))
check("a part that does not read is left out, the rest stands", [tuple(b)[:3] for b in wp.blocks_of("22-8:50>200,9-12:40,x")] == [(9, 12, 40)], wp.blocks_of("22-8:50>200,9-12:40,x"))

sys.path.insert(0, os.path.join(HERE, "../pol"))
import copy
import statistics
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pace_rules as rules
import pace_preview
import pace_formula

def writer(env, request):
    return subprocess.run(["bash", POL, "pace-apply"], env=env.env(), text=True,
                          input=json.dumps(request), capture_output=True, timeout=10)


def loaded(env, zone="America/New_York"):
    doc = json.loads(env.run(PACE, ["load", zone]))
    return dict(zone=zone, token=doc["token"], bank=doc["bank"])


before = os.environ.get("TZ")
os.environ["TZ"] = "America/New_York"
time.tzset()
for text, daily in [("14-23:w36,23-11:w38/2", 15), ("18-23:65,23-11:95", 0)]:
    env = Env()
    env.policy(mode="overnight", aim_pct=96, ramp_pct=2, daily_pct=daily, blocks=text)
    request = loaded(env)
    result = writer(env, request)
    check("import through the writer", result.returncode == 0, result.stderr)
    doc = json.loads(result.stdout)
    old = dict(mode="overnight", aim=96, ramp=2, daily=daily, day_aim=0,
               blocks=wp.blocks_of(text), **{"from": 22, "to": 8})
    for end in ("2026-03-11 12:00", "2026-11-04 12:00"):
        reset = when(end)
        errors = []
        for minute in range(10080):
            ts = reset-wp.WEEK_S+minute*60
            prior = wp.band(old, reset, ts)
            after = rules.evaluate(doc, ts, reset, 75)
            if any(prior[k] != after[k] for k in ("active", "aim", "start", "limit")):
                errors.append((ts, prior, after))
        check("%s %s · 10080 minutes · %d differences" % (text, end, len(errors)), not errors, errors[:1])
    sample = when("2026-03-08 03:30")
    a = rules.evaluate(doc, sample, reset=sample+86400)
    os.environ["TZ"] = "Asia/Tokyo"
    time.tzset()
    check("travel keeps original clock", a == rules.evaluate(doc, sample, sample+86400))
    os.environ["TZ"] = "America/New_York"
    time.tzset()
if before is None:
    del os.environ["TZ"]
else:
    os.environ["TZ"] = before
time.tzset()

s = dict(name="Test", zone="America/New_York", mode="always", aim_range=[1, 100],
         base=dict(aim=dict(shape="fixed", value=30), slowdown=dict(width=2, power=2)), rules=[])
bank = dict(version=1, revision=0, active="one", schedules={"one": s})
r = dict(id="night", name="Night", enabled=True, when=dict(hours=["22:00", "08:00"]),
         aim=dict(shape="line", op="add", basis="block", points=[[0, 0], [1, 10]]))
s["rules"].append(r)
rules.validate(bank)
for day, hours in (("2026-03-08T03:30:00-04:00", 9), ("2026-11-01T02:30:00-05:00", 11)):
    ts = rules.datetime.fromisoformat(day).timestamp()
    row = rules.evaluate(bank, ts, ts+86400, 34)
    tr = row["trace"][-1]
    check("actual %dh night" % hours, tr["last"]-tr["first"] == hours*3600 and row["aim"] == 35 and row["pressure"] == .25, row)
r["when"] = {"ahead_pp": {"min": 5, "max_exclusive": 20}}
r["aim"] = dict(op="add", shape="fixed", value=10)
t = int(time.time())
end = t+302400
def point(p=60, age=0):
    return rules.evaluate(bank, t, end, p, age)
check("unknown reading leaves lower value", point(60, 2000)["aim"] == point(None)["aim"] == 30 and point()["aim"] == 40)
r["when"] = {"until_reset_hours": {"max_exclusive": 84}}
check("strict reset edge", point()["aim"] == 30)
r["when"] = {"until_reset_hours": {"max_exclusive": 85, "min": 83}}
r["blend"] = {"in_minutes": 120, "out_minutes": 120}
check("overlapping blends multiply", point()["aim"] == 32.5)
r.pop("blend")
s["rules"].insert(0, dict(id="cap", name="Cap", enabled=True, when={}, aim=dict(op="min", shape="fixed", value=38)))
check("cap sees the lower addition", point()["aim"] == 38)
s["rules"].reverse()
check("higher rule can exceed a lower cap", point()["aim"] == 40)
s["rules"] = [r]
r["aim"] = dict(op="set", shape="formula", text="if(known(used_pct), used_pct+5, even_pct+6)", fallback=45)
check("formula handles missing meter", point(None)["aim"] == 56 and point()["aim"] == 65)
r["aim"]["text"] = "1/0"
check("runtime error keeps the band", point()["aim"] == 45 and point()["errors"])
for expr in ["week", "open(1)", "1**3", "1<2<3", "1 and 2", "1<2", "known(1)", "1"*513, "-"*20+"2", "abs(2,3)"]:
    try:
        pace_formula.parse(expr)
        check("reject "+expr[:20], False)
    except ValueError:
        check("reject "+expr[:20], True)
r["aim"]["text"] = "if(not (1>2) and (1==1 or 1/0>0), clamp(lerp(0,80,0.5)+min(abs(-5),max(1,2)),0,90),1/0)"
check("short circuit, clamp and interpolation", point()["aim"] == 42)
s["stop"] = False
check("stop disabled", point()["limit"] is None and point()["zone"] == "over")
s["stop"] = True
req = loaded(env)
req["bank"]["schedules"]["one"] = s
req["bank"]["active"] = "one"
with ThreadPoolExecutor(2) as pool:
    race = list(pool.map(lambda _: writer(env, req), range(2)))
check("only one competing revision wins", sorted(x.returncode for x in race) == [0, 2], [x.stderr for x in race])
env.week(80, reset_in_days=3.5)
check("new revision reaches actual hook", "done by 42%" in env.post("rev"), env.run(PACE, ["status"]))
check("preview follows the committed rule", json.loads(env.run(PACE, ["preview","--json"]))["hours"][12]["aim"] == 42)
check("new dispatch bump once", "deny" in env.pre_agent("new") and not env.pre_agent("new"))
req = loaded(env)
req["bank"]["override"] = dict(schedule=dict(s, mode="off"), start_at=env.now-1, end_at=env.now+3600)
result = writer(env, req)
check("explicit off", result.returncode == 0 and env.post("paused") == "", result.stderr)
env.now += 3600
check("expiry at exact endpoint", "weekly-pace" in env.post("past"))
request = loaded(env)
wrong = copy.deepcopy(request)
wrong["bank"]["schedules"]["one"]["rules"][0]["aim"]["text"] = "1/0"
check("formula fixture blocks Apply", writer(env,wrong).returncode != 0)
for key, value in (("zone", "No/Such_Zone"), ("aim_range", [80,20]), ("rules", [r]*65)):
    wrong = copy.deepcopy(request)
    wrong["bank"]["schedules"]["one"][key] = value
    check("writer rejects invalid "+key, writer(env,wrong).returncode != 0)
path = Path(env.pol)/"policy.json"
actual_store = json.loads(path.read_text())
corrupt = copy.deepcopy(actual_store)
corrupt["global"]["ops.weekpace_schedule"]["value"]["version"] = 2
path.write_text(json.dumps(corrupt))
check("unsupported version names recovery", json.loads(env.run(PACE,["load","UTC"]))["warning"])
check("recovery never adds a denial", env.pre_agent("recovery") == "")

path.write_text("{")
fallback = json.loads(env.run(PACE, ["status", "--json"]))
check("broken store uses last committed and reports it", fallback["revision"] == 3 and fallback["warning"] and fallback["zone"] == "stop", fallback)
path.write_text('{"global":{}}')
check("missing value after activation still recovers", json.loads(env.run(PACE, ["load", "UTC"]))["warning"])
check("generic setter refused", subprocess.run(["bash", POL, "clear", "ops.weekpace_schedule", "--global"],
      env=env.env(), capture_output=True).returncode != 0)
env2 = Env()
fake = dict(env2.env(), POL_ROOT=os.path.join(env2.root, ".claude/policy"), AI_AGENT="test")
os.makedirs(fake["POL_ROOT"])
check("agent refusal in temporary home", subprocess.run(["bash", POL, "pace-apply"], env=fake, input=b"{}",
      capture_output=True).returncode == 4)
q = dict(bank=bank, cursor=t, reset=end, now=t, trial=60)
actual = json.loads(env.run(PACE, ["batch"], q))
check("CLI and hook library agree", actual["current"] == point(), actual["current"])
zone = rules.ZoneInfo("America/New_York")
for day, h, expected in (("2026-03-08","02:30","03:00 -0400"), ("2026-11-01","01:30","01:30 -0400")):
    edge = rules.edge(zone,rules.date.fromisoformat(day),h)
    check(day+" shares a resolved endpoint",rules.datetime.fromtimestamp(edge,zone).strftime("%H:%M %z")==expected)
r["when"] = {}
r["aim"] = dict(shape="curve",op="set",basis="week",points=[[0,10],[.5,50],[1,90]],easing=["straight","round"])
check("rounded final segment", rules.evaluate(rules.validate(bank),t+151200,end)["aim"]==70)
r["aim"] = dict(shape="share",op="set",fraction=.25,fallback=40)
check("share left and fallback",point()["aim"] == 70 and point(None)["aim"] == 40)
r["aim"] = dict(shape="line",op="set",basis="week",start=6,rate_per_hour=.25,step_minutes=1440)
s["aim_range"] = [1,40]
check("daily step rate and final ceiling", [rules.evaluate(bank,end-wp.WEEK_S+86400*d,end)["aim"] for d in range(7)] == [6,12,18,24,30,36,40])
every_second = [(t, 10 + (t > 200) + (t > 5000)) for t in range(600)] + [(t, 11 + (t > 5000)) for t in range(4000, 5100)]
fewer = pace_preview.thin(every_second)
check("a past week is sent about a row a minute, with its ends, changes and gaps",
      len(fewer) < 45 and {(0, 10), (200, 10), (201, 11), (599, 11), (4000, 11), (5000, 11), (5001, 12), (5099, 12)} <= set(fewer), fewer)
for count in (12, 64):
    s["rules"] = [dict(r, id=str(i), aim=dict(shape="fixed", op="add", value=1), when={}) for i in range(count)]
    speeds = []
    for _ in range(5):
        started = time.perf_counter()
        pace_preview.batch(q)
        speeds.append(1000*(time.perf_counter()-started))
    started = time.perf_counter()
    for _ in range(200):
        point()
    print("%d rules · point %.3f ms · batch median %.2f ms" % (count, 5*(time.perf_counter()-started), statistics.median(speeds)))

import when as shared_when

zone = os.environ.get("TZ")
os.environ["TZ"] = "UTC"
time.tzset()
try:
    blocks = wp.blocks_of("9-12:60,22-8:70@wd,20-6:85@2026-12-16,0-0:90")
    spans = [{"zone": "UTC", "hours": ["09:00", "12:00"]},
             {"zone": "UTC", "hours": ["22:00", "08:00"], "weekdays": ["mon", "tue", "wed", "thu", "fri"]},
             {"zone": "UTC", "hours": ["20:00", "06:00"], "dates": ["2026-12-16", "2026-12-16"]},
             {"zone": "UTC", "all_day": True}]
    start = when("2026-12-14 00:00")
    differences = 0
    for stamp in range(int(start), int(start) + 14 * 86400, 60):
        differences += sum((wp.begins(block, stamp) is not None) != shared_when.match_schedule(span, stamp).applies
                           for block, span in zip(blocks, spans))
    check("two weeks at every minute: four Pace clock forms, %d differences" % differences,
          len(blocks) == len(spans) and differences == 0)
finally:
    if zone is None:
        os.environ.pop("TZ")
    else:
        os.environ["TZ"] = zone
    time.tzset()

e.policy(mode="always", aim_pct=75, ramp_pct=3, blocks="none", daily_pct=0, day_aim_pct=0)
e.week(17)
before_when = e.post("when-off")
original_env = e.env
e.env = lambda: {**original_env(), "GCC_WHEN": "1", "POL_NOW": str(e.now),
                 "FACTS_ROOT": os.path.join(e.root, "facts")}
with open(os.path.join(e.pol, "when.json"), "w") as f:
    json.dump({"version": 1, "revision": 1, "rows": [
        {"id": "pace", "target": "ops.weekpace_aim_pct", "rules": [{"id": "quiet", "value": 18}]}]}, f)
with_when = e.post("when-on")
check("the real usage hook reads Pace's conditional aim and appends one reason",
      before_when == "" and "done by 18%" in with_when and with_when.endswith(" Always."), with_when)

# Watch the week is the one switch: off quiets Pace on the very next call, on brings it back
def watch(*args):
    r = subprocess.run(["bash", POL] + list(args), capture_output=True, text=True, env=e.env())
    assert r.returncode == 0, r.stderr
    time.sleep(0.02)


loud = "done by 18%" in e.post("watch-1")
watch("set", "ops.usage_watch_7d", "off", "--global")
hushed = [e.post("watch-2"), e.pre_agent("watch-2")]
said = e.run(PACE, ["status"])
watch("set", "ops.usage_watch_7d", "on", "--global")
check("Watch the week off quiets Pace at once, on brings it back",
      loud and hushed == ["", ""] and said == "Off with Watch the week" and "done by 18%" in e.post("watch-3"), (loud, hushed, said))

# the week started again early, under the same reset time, while one session stays stuck on an old figure
e.week(4, past=[(3, 97), (1.5, 98)])
with open(e.history, "a") as f:
    for hours_ago, sid, p in ((1.4, "stuck", 34), (1.3, "stuck", 34), (1, "x", 2), (0.9, "stuck", 34), (0.5, "x", 3), (0.2, "stuck", 34)):
        f.write("[%s] sid=%s | rate_7d=%d rate_7d_resets=%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.now - hours_ago * 3600)), sid, p, e.reset))
code = "import json, weekpace as w, pace_preview as p; h = w.history(%d); print(json.dumps([[v for _, v in h], w.burn(h, 4), [v for r in p.replay() for _, v in r['rows']]]))" % e.reset
r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(e.env(), PYTHONPATH=os.path.dirname(PACE)), timeout=30)
got = json.loads(r.stdout or "[[], 0, []]")
check("a week started again early is followed down, whatever a stuck session says, and its pace counts from there",
      got[0] == [97, 98, 98, 98, 2, 2, 3, 3] and abs(got[1] - 2) < 0.1 and got[2][-1:] == [3] and 2 in got[2], (got, r.stderr[-300:]))

# the chart's dots follow the usual day of the forecast on Usage, and the last two hours only without one
os.makedirs(os.path.join(e.root, "facts", "now"), exist_ok=True)
ends = []
for day_of_use, of_week in ((12, e.reset), (12, e.reset - 604800)):
    with open(os.path.join(e.root, "facts", "now", "claude.outlook.json"), "w") as f:
        json.dump({"state": "good", "good_until": e.now + 3600, "resets_at": of_week, "more": {"usual_day": day_of_use}}, f)
    code = "import json, sys, pace_preview as p; q = p.batch(json.load(sys.stdin))['points']; print(json.dumps([[x['at'], x['pct']] for x in q if x['projected']][-1]))"
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps({"bank": bank}), capture_output=True, text=True,
                       env=dict(e.env(), PYTHONPATH=os.path.dirname(PACE)), timeout=30)
    ends.append(json.loads(r.stdout or "[0, 0]"))
usual, recent = ends
check("the chart's projection is the usual day's, or the last hours' without a forecast for this week",
      abs(usual[1] - min(100, 4 + 0.5 * (usual[0] - e.now) / 3600)) < 0.5 and abs(recent[1] - min(100, 4 + 2 * (recent[0] - e.now) / 3600)) < 3, (ends, r.stderr[-300:]))

shutil.rmtree(e.root, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)

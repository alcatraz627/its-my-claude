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
REGISTRY = os.path.expanduser("~/.claude/policy/registry.json")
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
        return dict(os.environ, USAGE5H_LIMITS=self.limits, USAGE5H_DIR=self.dir, USAGE5H_TURN_STATE=self.turn,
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
        os.utime(self.limits, (self.now - age_s, self.now - age_s))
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
check("the daily step caps a block too", "done by 10%" in e.post("capped"))
by = {h["offset"]: h for h in json.loads(e.run(PACE, ["preview", "--json", "--set", "blocks=18-19:33+19-20:44"]))["hours"]}
check("a panel can try blocks before they are saved", by[0]["aim"] == 10 and len(by) == 25, by[0])

shutil.rmtree(e.root, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)

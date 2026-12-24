#!/usr/bin/env python3
"""Tests for facts, in a scratch folder with made-up sources. Run: python3 facts.test.py"""
import json
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
F = os.environ.get("FACTS_BIN", os.path.join(HERE, "facts"))
T = tempfile.mkdtemp(prefix="facts-test-")
SRC, ROOT = os.path.join(T, "src"), os.path.join(T, "root")
os.makedirs(SRC)
T0, fails = 1_800_000_000, 0


def ok(name, good, got=""):
    global fails
    fails += not good
    print("%s  %s%s" % ("pass" if good else "FAIL", name, "" if good else "  (got: %s)" % (got,)))


def env(at=T0, **kw):
    base = dict(os.environ, FACTS_ROOT=ROOT, FACTS_SOURCES=SRC, FACTS_NOW=str(at), FACTS_IDLE_MIN="0", FACTS_AGENT_MIN="0")
    return {**base, **{k: str(v) for k, v in kw.items()}}


def run(*a, at=T0, **kw):
    r = subprocess.run([sys.executable, F, *a], capture_output=True, text=True, env=env(at, **kw))
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def source(name, code, **decl):
    with open(os.path.join(SRC, name + ".py"), "w") as f:
        f.write(code)
    d = dict(about="test", facts=["a.b"], run=[sys.executable, os.path.join(SRC, name + ".py")], every_min=30, stale_min=60, timeout_s=3)
    with open(os.path.join(SRC, name + ".json"), "w") as f:
        json.dump(dict(d, **decl), f)


def says(reading):
    return "import json\nprint(json.dumps(%r))" % reading


when_root = os.path.join(T, "when")
os.makedirs(when_root)
when_path = os.path.join(when_root, "when.json")
answers_path = os.path.join(when_root, "when.answers.json")
with open(when_path, "w") as f:
    json.dump({"version": 1, "revision": 1, "rows": [
        {"id": "fixture", "target": "appetite.fixture", "base": "usual", "rules": [
            {"id": "hot", "value": "less", "when": {"meter": {"id": "codex.week", "gt": 70}},
             "end": {"until": T0 + 180}}]}]}, f)
source("fixture", "", pushed=True, facts=["codex.week"])
hook = {"GCC_WHEN": "1", "POL_ROOT": when_root}
ok("a pushed reading publishes the finished answer", run("put", "codex.week", "72", **hook)[0] == 0
   and json.load(open(answers_path))["answers"]["fixture"]["value"] == "less")
with open(answers_path, "w") as f:
    f.write("{incomplete")
ok("the next facts tick repairs a missed answer publication and records expiry",
   run("tick", at=T0 + 180, **hook)[0] == 0
   and json.load(open(answers_path))["answers"]["fixture"]["value"] == "usual"
   and json.load(open(when_path))["rows"][0]["rules"][0]["enabled"] is False)

source("one", says({"a.b": {"value": 7}}), history=True)
ok("a fact nobody has read is not known, never zero", run("get", "a.b") == (4, "", "a.b: nothing has read it yet"), run("get", "a.b"))
ok("a wake reads a source that is due", run("tick")[0] == 0 and run("get", "a.b")[:2] == (0, "7"), run("get", "a.b"))
source("one", says({"a.b": {"value": 8}}), history=True)
run("tick", at=T0 + 600)
ok("a source is left alone until its time", run("get", "a.b", at=T0 + 600)[1] == "7")
run("tick", at=T0 + 1800)
ok("and read again at its time", run("get", "a.b", at=T0 + 1800)[1] == "8")
ok("a reading stops counting once it is too old", run("get", "a.b", at=T0 + 1800 + 3601)[0] == 4)
ok("a clock that jumped back does not freeze a source", run("tick", at=T0 - 86400)[0] == 0 and run("get", "a.b", at=T0 - 86400)[0] == 0)
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 50, "resets_at": T0 + 600}}))
run("tick")
ok("a limit that has reset is not reported as the old figure", run("get", "a.b", at=T0 + 601)[0] == 4)
source("one", says({"a.b": {"value": None, "why": "this plan has none"}}))
run("run", "one")
ok("'there is none' differs from 'not known'", run("get", "a.b") == (3, "", "a.b: this plan has none"), run("get", "a.b"))
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 7}}))
run("tick")
source("one", "raise SystemExit('the account is signed out')")
ok("a failed read is loud", run("tick", at=T0 + 1800)[0] == 1)
ok("one failure inside a reading's time changes nothing", run("get", "a.b", at=T0 + 1801)[1] == "7")
for k in (3700, 5500):
    run("tick", at=T0 + k)
code, out, err = run("get", "a.b", "--json", at=T0 + 5501)
d = json.loads(out)
ok("later failures say why and keep the last good reading apart", code == 4 and d["value"] is None and d["last"]["value"] == 7 and "signed out" in d["why"], out)
run("tick", at=T0 + 7300)
ok("and still keep it after more of them", json.loads(run("get", "a.b", "--json", at=T0 + 7301)[1])["last"]["value"] == 7)
ok("three failures in a row show in the list", "! one: failed" in run("list", at=T0 + 7301)[1], run("list", at=T0 + 7301)[1])
shutil.rmtree(ROOT)

child_lock = os.path.join(T, "child.lock")
source("one", "import fcntl,os,subprocess,time\n"
       "lock=os.open(%r, os.O_CREAT|os.O_WRONLY, 0o600)\n"
       "fcntl.flock(lock, fcntl.LOCK_EX)\n"
       "subprocess.Popen(['sleep','60'], pass_fds=(lock,))\n"
       "os.close(lock)\ntime.sleep(60)" % child_lock, timeout_s=1)
began = time.time()
ok("a source that hangs is ended", run("tick")[0] == 1 and time.time() - began < 10)
with open(child_lock) as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        gone = True
    except BlockingIOError:
        gone = False
ok("with everything it started", gone)
for what, code in (("nothing", "print('{}')"), ("words", "print('hello')"), ("a fact it never declared", says({"a.b": {"value": 1}, "a.c": {"value": 1}, "c.d": {"value": 2}})), ("only part", says({"a.c": {"value": 1}}))):
    shutil.rmtree(ROOT)
    source("one", code, facts=["a.b", "a.c"])
    ok("a source that returns %s is a failure" % what, run("tick")[0] == 1 and run("get", "a.b")[0] == 4)
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 1}, "m.x": {"value": 91}}), facts=["a.b", "m.*"])
run("tick")
source("one", says({"a.b": {"value": 1}}), facts=["a.b", "m.*"])
run("run", "one", at=T0 + 60)
ok("a model's limit that is no longer sent stops counting", run("get", "m.x", at=T0 + 61)[0] == 3, run("get", "m.x", at=T0 + 61))
source("one", says({"a.b": {"value": 2}}), facts=["a.b", "a.c"])
ok("an incomplete answer changes nothing", run("run", "one", at=T0 + 120)[0] == 1 and run("get", "a.b", at=T0 + 121)[1] == "1")
shutil.rmtree(ROOT)

tally = os.path.join(T, "tally")
source("one", "import json,time\nopen(%r,'a').write('x')\ntime.sleep(1)\nprint(json.dumps({'a.b':{'value':1}}))" % tally)
ps = [subprocess.Popen([sys.executable, F, "tick"], env=env()) for _ in range(4)]
[p.wait() for p in ps]
ok("four wakes at once read a source once", open(tally).read() == "x", open(tally).read())
os.remove(tally)
ps = [subprocess.Popen([sys.executable, F, "run", "one"], env=env()) for _ in range(4)]
[p.wait() for p in ps]
ok("and so do four runs asked for by hand", open(tally).read() == "x", open(tally).read())
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 1}}), rests=True)
run("tick", FACTS_IDLE_MIN=500, FACTS_AGENT_MIN=2)
ok("the owner being away does not stop reading while agents work", run("get", "a.b")[0] == 0)
shutil.rmtree(ROOT)
run("tick", FACTS_IDLE_MIN=2, FACTS_AGENT_MIN=500)
ok("nor does idle agents while the owner is here", run("get", "a.b")[0] == 0)
shutil.rmtree(ROOT)
run("tick", FACTS_IDLE_MIN=500, FACTS_AGENT_MIN=500)
ok("with both quiet it rests", run("get", "a.b")[0] == 4)
run("tick", at=T0 + 60)
ok("and reads on the first wake after", run("get", "a.b", at=T0 + 60)[0] == 0)
stored = subprocess.run(["grep", "-rilE", "idle|input", ROOT], capture_output=True, text=True).stdout
ok("input idle time is never written down", stored == "", stored)
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 60, "at": T0 - 100}}), shares=True)
source("two", says({"a.b": {"value": 61, "at": T0 - 10}}), shares=True)
run("tick")
run("run", "one")
ok("with two sources the newest reading stands", run("get", "a.b")[1] == "61", run("get", "a.b"))
source("two", says({"a.b": {"value": 61}}))
ok("two sources must agree to share a fact", run("check")[0] == 1 and "both must say" in run("check")[1], run("check")[1])
os.remove(os.path.join(SRC, "two.json"))
shutil.rmtree(ROOT)

source("one", says({"a.b": {"value": 1}}), history=True)
for k, v in enumerate((1, 1, 2)):
    source("one", says({"a.b": {"value": v}}), history=True)
    run("run", "one", at=T0 + k * 60)
h = [json.loads(x)["value"] for x in open(os.path.join(ROOT, "history", "a.b.jsonl"))]
ok("history keeps changes, not repeats", h == [1, 2], h)
shutil.rmtree(ROOT)

source("pushy", "", pushed=True, facts=["p.q"], run=None, every_min=None)
ok("a pushed reading is kept", run("put", "p.q", "5")[0] == 0 and run("get", "p.q")[1] == "5", run("get", "p.q"))
ok("only a source that pushes may hand one over", run("put", "a.b", "5")[0] == 2)
ok("a name cannot leave the folder", run("get", "../../x")[0] not in (0, 3))
source("bad", "", about="", stale_min=0)
ok("a bad declaration is named and the rest still run", run("check")[0] == 1 and run("tick")[0] == 0 and run("get", "a.b")[0] == 0, run("check")[1])


def real(name, **kw):
    r = subprocess.run([sys.executable, os.path.join(HERE, "sources", name + ".py")], capture_output=True, text=True, env=dict(os.environ, **kw))
    return r.returncode, json.loads(r.stdout) if r.returncode == 0 else r.stderr


def given(name, data):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    return p


week, five = {"usedPercent": 41, "windowDurationMins": 10080, "resetsAt": 5}, {"usedPercent": 9, "windowDurationMins": 300, "resetsAt": 6}
for what, a, b, has5 in (("second, beside 5 hours", five, week, True), ("first, alone", week, None, False)):
    c, d = real("codex-limits", FACTS_CODEX_FILE=given("cx", {"rateLimits": {"limitId": "codex", "primary": a, "secondary": b}}))
    ok("Codex's week is found when it comes " + what, c == 0 and d["codex.week"]["value"] == 41 and (d["codex.five_hour"]["value"] == 9) == has5, d)
c, d = real("codex-limits", FACTS_CODEX_FILE=given("cx", {"rateLimits": {"limitId": "codex", "primary": five, "secondary": None}}))
ok("Codex's 5 hours are never taken for its week", c != 0, d)
c, d = real("codex-limits", FACTS_CODEX_FILE=given("cx", {"rateLimits": {"limitId": "codex", "primary": week}, "rateLimitsByLimitId": {"codex": {"primary": week}, "x": {"limitName": "GPT Astra", "primary": dict(week, usedPercent=3)}}}))
ok("a second Codex limit gets its own name", c == 0 and d.get("codex.week.gpt-astra", {}).get("value") == 3, d)
rep = {"usage_report": {"rate_limits": {"limits": [{"kind": "weekly_all", "group": "weekly", "percent": 60, "resets_at": "2026-12-21T17:00:00+00:00", "scope": None},
       {"kind": "weekly_scoped", "group": "weekly", "percent": 6, "resets_at": None, "scope": {"model": {"display_name": "Fable"}}}]}}}
c, d = real("claude-usage", FACTS_USAGE_FILE=given("us", '{"type":"system"}\n' + json.dumps(rep)))
ok("Fable's own week is read", c == 0 and d["claude.week.fable"]["value"] == 6 and d["claude.week"]["resets_at"] == 1797872400, d)
c, d = real("claude-usage", FACTS_USAGE_FILE=given("us", '{"type":"result","result":"Current week: 60%"}'))
ok("a report whose shape changed fails instead of guessing", c != 0, d)
W = os.path.join(T, "w"); os.makedirs(W)
for fh in (None, {"pct": 22, "src_at": 124}):
    json.dump({"week": {"pct": 61, "src_at": 123}, "resets_at_weekly": "5", **({"5h": fh, "resets_at": "9"} if fh else {})}, open(W + "/.limits.json", "w"))
    c, d = real("claude-live", FACTS_WIDGETS=W)
    ok("the status line's week keeps the time it was confirmed%s" % (", with 5 hours" if fh else ", without 5 hours"),
       c == 0 and d["claude.week"]["at"] == 123 and d["claude.five_hour"]["value"] == (22 if fh else None), d)


day, log = 86400, os.path.join(T, "meter.log")
def meter(rows):
    with open(log, "w") as f:
        f.writelines("[%s]%s rate_7d=%d rate_7d_resets=%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)), "".join(" sid=" + w for w in who), p, r) for at, p, r, *who in rows)
noon = time.mktime(time.strptime(time.strftime("%Y-%m-%d") + " 12", "%Y-%m-%d %H"))
this, other = int(noon + 5 * day), int(noon + 4 * day)
past = [(noon - k * day, p, int(noon - 2 * day)) for k, p in ((10, 5), (9, 25), (8, 65), (7, 95), (6, 99), (5, 99))]
meter(past + [(noon - 2 * day, 10, this), (noon - 1.9 * day, 90, other), (noon - day, 30, this), (noon - day + 60, 12, this), (noon, 50, this)])
c, d = real("claude-outlook", FACTS_METER_LOG=log, FACTS_WIDGETS=W)
ok("the outlook needs five days of use before it speaks", c == 0 and d["claude.outlook"]["value"] is None, d)
meter([(noon - 13 * day, 1, int(noon - 9 * day)), (noon - 12 * day, 11, int(noon - 9 * day))] + past + [(noon - 2 * day, 10, this), (noon - 1.9 * day, 90, other), (noon - day, 30, this), (noon - day + 60, 12, this), (noon, 50, this)])
c, d = real("claude-outlook", FACTS_METER_LOG=log, FACTS_WIDGETS=W)
o = d["claude.outlook"].get("more") if c == 0 else {}
ok("it uses the owner's own slowest and quickest days, keeps accounts apart, and leaves out days after a week ran out",
   (o.get("from"), o.get("slow_day"), o.get("usual_day"), o.get("quick_day"), o.get("days")) == (50, 10, 20, 40, 5), d)
with open(log, "a") as f:          # a session still on the other account rises after the switch
    f.write("[%s] rate_7d=95 rate_7d_resets=%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(noon + 60)), other))
json.dump({"week": {"pct": 50}, "resets_at_weekly": str(this)}, open(W + "/.limits.json", "w"))
c, d = real("claude-outlook", FACTS_METER_LOG=log, FACTS_WIDGETS=W)
o = d["claude.outlook"].get("more") if c == 0 else {}
ok("after an account switch it follows the account the meter shows, not the last one that rose", (o.get("from"), o.get("days")) == (50, 5), d)
with open(log, "a") as f:          # the week starts again early; a session stuck on an old figure keeps repeating it
    for k, (who, pct) in enumerate([("live", 50), ("stuck", 34), ("stuck", 34), ("live", 2), ("stuck", 34), ("live", 3), ("stuck", 34)]):
        f.write("[%s] sid=%s rate_7d=%d rate_7d_resets=%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(noon + 120 + k)), who, pct, this))
c, d = real("claude-outlook", FACTS_METER_LOG=log, FACTS_WIDGETS=W)
o = d["claude.outlook"].get("more") if c == 0 else {}
ok("a week started again early is counted from there, whatever a stuck session says", (o.get("from"), o.get("days")) == (3, 5), d)
json.dump({"week": {"pct": 61}, "resets_at_weekly": "5"}, open(W + "/.limits.json", "w"))

P = os.path.join(T, "projects", "p"); os.makedirs(P)
def reply(mid, at, model, out, **u):
    return json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at)), "message": {"id": mid, "model": model, "usage": dict(u, output_tokens=out)}}) + "\n"
start = noon - 2 * day          # the week on this meter starts there, so it must not depend on the hour of the test
meter([(start + k * 3600, k * 5, this) for k in range(7)])
rows = [reply("m%d" % k, start + k * 3600 + 60, "claude-opus-5-5", 1_000_000) for k in range(6)]
with open(P + "/a.jsonl", "w") as f:
    f.writelines(rows + [rows[0], rows[1][:40]])
kw = dict(FACTS_METER_LOG=log, FACTS_WIDGETS=W, FACTS_PROJECTS=os.path.join(T, "projects"), FACTS_ROOT=ROOT)
c, d = real("claude-tokens", **kw)
ok("a reply written twice is counted once, and a half-written one waits", c == 0 and d["claude.tokens"]["value"] == 6_000_000, d)
ok("a point is worth what was spent while the meter rose", c == 0 and d["claude.point"]["value"] == 4.0, d)
with open(P + "/a.jsonl", "a") as f:
    f.write(rows[1][40:] + reply("new", start + 7 * 3600, "claude-opus-5-5", 5))
shutil.copy(P + "/a.jsonl", P + "/b.jsonl")
c, d = real("claude-tokens", **kw)
ok("the next run adds only what is new, and a resumed copy adds nothing", c == 0 and d["claude.tokens"]["value"] == 6_000_005, d)
with open(P + "/a.jsonl", "a") as f:
    f.write(reply("odd", start + 8 * 3600, "claude-newer-9", 900_000))
c, d = real("claude-tokens", **kw)
ok("a model with no price is never counted as free", c == 0 and d["claude.point"]["value"] is None and "price" in d["claude.point"]["why"], d)

# what keeping a session warm costs: ten sessions, each left alone, pinged, pinged into work, then come back to cold
kw_root, kw_log = os.path.join(T, "kwp"), os.path.join(T, "events.jsonl")
os.makedirs(os.path.join(kw_root, "p"))
wall = time.time() - 2 * 86400
def row(at, kind, n="", **u):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))
    if kind == "user":
        return {"type": "user", "timestamp": stamp, "message": {"content": "x"}}
    return {"type": "assistant", "timestamp": stamp, "message": {"id": n, "model": "claude-opus-5-5", "content": [{"type": "tool_use"}] if kind == "tool" else [], "usage": u}}
with open(kw_log, "w") as log_f:
    for i in range(10):
        with open(os.path.join(kw_root, "p", "s%d.jsonl" % i), "w") as f:
            for r in (row(wall, "user"), row(wall + 5, "reply", "a%d" % i, cache_read_input_tokens=10),
                      row(wall + 3300, "user"), row(wall + 3305, "reply", "b%d" % i, cache_read_input_tokens=1_000_000),
                      row(wall + 6600, "user"), row(wall + 6605, "tool", "c%d" % i, output_tokens=1_000_000), row(wall + 6700, "reply", "d%d" % i, output_tokens=1_000_000),
                      row(wall + 20000, "user"), row(wall + 20005, "reply", "e%d" % i, cache_creation_input_tokens=1_000_000, cache_creation={"ephemeral_1h_input_tokens": 1_000_000})):
                f.write(json.dumps(r) + "\n")
        for at in (3300, 6600):
            log_f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(wall + at)), "sid": "s%d" % i, "ev": "wake", "action": "warm"}) + "\n")
c, d = real("keepwarm-costs", FACTS_PROJECTS=kw_root, FACTS_KEEPWARM=kw_log)
ok("a ping that turned into work is not priced as a ping", c == 0 and d["keepwarm.ping"]["more"]["models"]["claude-opus-5-5"] == {"mid": .2, "low": .2, "high": .2, "n": 10}, d)
ok("a cold start is the context written again after an hour away", d["keepwarm.cold"]["value"] == 8.0 and d["keepwarm.cold"]["more"]["models"]["claude-opus-5-5"]["n"] == 10, d)
ok("with too few to judge it says so", d["keepwarm.checkpoint"]["value"] is None and "fewer than" in d["keepwarm.checkpoint"]["why"], d)

cx, t = os.path.join(T, "codex"), time.time()
folder = time.strftime(cx + "/%Y/%m/%d", time.localtime(t - 86400)); os.makedirs(folder)
open(folder + "/a.jsonl", "w").close()
source("one", says({"a.b": {"value": 1}}), rests=True)
for f in ("bad", "pushy"):
    os.remove(os.path.join(SRC, f + ".json"))
e = {k: v for k, v in env(int(t), FACTS_IDLE_MIN=500, FACTS_CODEX_SESSIONS=cx, FACTS_CLAUDE_SESSIONS=T).items() if k != "FACTS_AGENT_MIN"}
subprocess.run([sys.executable, F, "tick"], env=e)
ok("Codex work begun before midnight still counts as work", subprocess.run([sys.executable, F, "get", "a.b"], env=e, capture_output=True).returncode == 0)
shutil.rmtree(T)
print("\n%d failed" % fails)
sys.exit(1 if fails else 0)

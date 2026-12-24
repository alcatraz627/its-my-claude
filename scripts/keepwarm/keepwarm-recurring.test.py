"""Checks keep-warm's recurring job, its decision function, the return model, the cold gate and /away.

Run: python3 ~/.claude/scripts/keepwarm/keepwarm-recurring.test.py
"""
import datetime as dt
import hashlib
import importlib.util
import inspect
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

KW = os.path.join(HERE, "keepwarm.py")
T = tempfile.mkdtemp()
SWITCH = os.path.join(T, "on")
open(SWITCH, "w").close()
LIMITS = os.path.join(T, "limits.json")
MODEL = os.path.join(T, "model.json")
INDEX = os.path.join(T, "index.jsonl")
# Copernican coefficients: 50% at an hour away, 25% at 3 hours, whatever the clock says.
json.dump({"coef": [0, -1, 0, 0, 0, 0]}, open(MODEL, "w"))
ENV = dict(os.environ, KEEPWARM_DIR=os.path.join(T, "kw"), KEEPWARM_SWITCH=SWITCH, CLAUDE_CODE_ENTRYPOINT="cli",
           KEEPWARM_NO_STATUSLINE="1", USAGE5H_LIMITS=LIMITS, USAGE5H_DIR=os.path.join(T, "u5"),
           USAGE5H_CLAUDE_JSON=os.path.join(T, "claude.json"), KEEPWARM_TASK_STORE=os.path.join(T, "tasks"),
           KEEPWARM_ONESHOT_FILE=os.path.join(T, "oneshot"), KEEPWARM_MODEL=MODEL, KEEPWARM_HOUR="15",
           KEEPWARM_COLD_GATE_MUTE=os.path.join(T, "mute"), KEEPWARM_CHECKPOINTS=INDEX,
           USAGE_GATE_FILE=os.path.join(T, "gate.json"), USAGE_GATE_PCT="90",
           KEEPWARM_CRON_FILE=os.path.join(T, "cron"), KEEPWARM_WATCH_5H="on", KEEPWARM_WATCH_7D="on",
           KEEPWARM_WAKE_DIR=os.path.join(T, "wake"))
open(ENV["KEEPWARM_CRON_FILE"], "w").close()
os.makedirs(ENV["KEEPWARM_TASK_STORE"])
json.dump({"oauthAccount": {"organizationUuid": "org-a"}}, open(ENV["USAGE5H_CLAUDE_JSON"], "w"))
json.dump({"5h": {"pct": 10}, "week": {"pct": 10}}, open(ENV["USAGE_GATE_FILE"], "w"))


def limits(pct, reset_s=7200):
    json.dump({"5h": {"pct": pct}, "resets_at": str(int(time.time() + reset_s))}, open(LIMITS, "w"))


limits(10)


def transcript(tokens, age_min=None):
    p = os.path.join(T, "t-%d-%s.jsonl" % (tokens, age_min))
    row = {"type": "assistant", "message": {"usage": {"input_tokens": 0, "cache_read_input_tokens": tokens,
                                                      "cache_creation_input_tokens": 0}}}
    if age_min is not None:
        when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=age_min)
        row["timestamp"] = when.isoformat().replace("+00:00", "Z")
    open(p, "w").write(json.dumps(row) + "\n")
    return p


def hook(cmd, env=None, **inp):
    r = subprocess.run([sys.executable, KW, cmd], input=json.dumps(inp), capture_output=True, text=True, env=env or ENV)
    return json.loads(r.stdout) if r.stdout.strip() else {}


def state(sid):
    return json.load(open(os.path.join(T, "kw", sid + ".json")))


def set_state(sid, **kw):
    st = state(sid)
    st.update(kw)
    json.dump(st, open(os.path.join(T, "kw", sid + ".json"), "w"))


def ctx(out):
    return (out.get("hookSpecificOutput") or {}).get("additionalContext", "")


def begin(sid):
    """A session that has armed its job and finished a turn."""
    hook("hook-start", session_id=sid)
    hook("hook-prompt", session_id=sid, prompt="work")
    hook("hook-stop", session_id=sid)


def fire(sid, tokens=300000, cache=45, away=None, env=None, typed_ago=None):
    now = time.time()
    gone = now - (away if away is not None else cache) * 60
    # The owner last typed when the absence began, so a dump is not held back as "just wrote".
    set_state(sid, last_activity=now - cache * 60, work_at=gone,
              typed_at=gone if typed_ago is None else now - typed_ago * 60)
    return hook("hook-prompt", env=env, session_id=sid, prompt="[keepwarm] idle check",
                transcript_path=transcript(tokens), cwd="/tmp/proj")


def events(sid):
    path = os.path.join(T, "kw", "events.jsonl")
    return [r for r in map(json.loads, open(path)) if r["sid"] == sid] if os.path.exists(path) else []


# Claude Code discards a block from an async hook, so a passing test above proves nothing
# unless the real registration can deliver it. Reads the live settings file.
with open(os.path.expanduser("~/.claude/settings.json")) as f:
    live_hooks = json.load(f)["hooks"]
with open(os.path.join(HERE, "..", "hooks", "stop-gates.txt")) as f:
    expect("the arbiter runs the Stop hook", sum("keepwarm.py hook-stop" in line for line in f) == 1)
registered = [h for g in live_hooks["Stop"] for h in g["hooks"] if "stop-arbiter.py" in h.get("command", "")]
expect("the arbiter is registered once", len(registered) == 1)
expect("the arbiter is not async, so a block reaches the session", not registered[0].get("async"))
for event, mode in (("SessionStart", "hook-start"), ("UserPromptSubmit", "hook-prompt")):
    expect("keep-warm's %s is registered on %s" % (mode, event),
           any("keepwarm.py " + mode in h.get("command", "") for g in live_hooks[event] for h in g["hooks"]))


def job_transcript(name, rows):
    """A transcript holding the given rows, for checking what counts as a created job."""
    p = os.path.join(T, "job-%s.jsonl" % name)
    with open(p, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return p


def cron_row(prompt="[keepwarm] idle check", age_s=0):
    when = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=-age_s)
    return {"type": "assistant", "timestamp": when.isoformat().replace("+00:00", "Z"), "message": {"content": [
        {"type": "tool_use", "name": "CronCreate", "input": {"cron": "1-59/20 * * * *", "prompt": prompt}}]}}


# The model was told to create its job and did not (the ~/Movies session, 2026-11-02).
quiet = job_transcript("none", [{"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}}])
hook("hook-start", session_id="jm1")
hook("hook-prompt", session_id="jm1", prompt="work")
out = hook("hook-stop", session_id="jm1", transcript_path=quiet)
expect("a turn that never created the job is blocked once", out.get("decision") == "block")
expect("the block carries the arm instruction", "CronCreate" in out.get("reason", ""))
expect("the statusline no longer promises a ping", "armed_at" not in state("jm1"))
out = hook("hook-stop", session_id="jm1", transcript_path=quiet, stop_hook_active=True)
expect("the re-asked turn is not blocked again", out == {})
expect("and an unconfirmed job still promises no ping", "armed_at" not in state("jm1"))

# Created after being told: confirmed, and the statusline may show the ping.
made = job_transcript("made", [cron_row()])
hook("hook-start", session_id="jm2")
hook("hook-prompt", session_id="jm2", prompt="work")
time.sleep(0.01)
made = job_transcript("made", [cron_row()])
out = hook("hook-stop", session_id="jm2", transcript_path=made)
expect("a created job is not re-asked", out == {})
expect("a created job is recorded", state("jm2").get("job_seen") is True)
expect("a created job shows its next ping", "armed_at" in state("jm2"))

# A job from before a resume died with its process, so it does not count.
old = job_transcript("old", [cron_row(age_s=3600)])
hook("hook-start", session_id="jm3", source="resume")
hook("hook-prompt", session_id="jm3", prompt="work")
out = hook("hook-stop", session_id="jm3", transcript_path=old)
expect("a job older than the instruction does not count", out.get("decision") == "block")

# Reading about the job is not creating it, nor is a job for something else. Each row
# carries a real tool_use shape, so only the check it is aimed at can reject it, and a
# mention of [keepwarm] keeps the other job's row past the fast string filter.
for sid, row_type, prompt, label in (
        ("jm4a", "user", "[keepwarm] idle check", "a user row quoting the tool call does not count"),
        ("jm4b", "assistant", "[other] thing, not the [keepwarm] job", "a job for something else does not count")):
    hook("hook-start", session_id=sid)
    hook("hook-prompt", session_id=sid, prompt="work")
    time.sleep(0.01)
    # Stamped after the instruction, so its age cannot be what rejects it.
    row = cron_row(prompt=prompt)
    row["type"] = row_type
    out = hook("hook-stop", session_id=sid, transcript_path=job_transcript(sid, [row]))
    expect(label, out.get("decision") == "block")

# The re-ask is capped, so a model that keeps ignoring it cannot nag every turn.
hook("hook-start", session_id="jm5")
hook("hook-prompt", session_id="jm5", prompt="work")
results = [hook("hook-stop", session_id="jm5", transcript_path=quiet).get("decision") for _ in range(5)]
expect("re-asks stop after the cap", results == ["block", "block", "block", None, None])
expect("giving up is logged once", sum(e["ev"] == "arm-failed" for e in events("jm5")) == 1)

# A fired wake proves the job, and an unreadable transcript never blocks.
hook("hook-start", session_id="jm6")
hook("hook-prompt", session_id="jm6", prompt="work")
out = hook("hook-stop", session_id="jm6", transcript_path=os.path.join(T, "missing.jsonl"))
expect("an unreadable transcript does not block", out == {})
hook("hook-start", session_id="jm7")
hook("hook-prompt", session_id="jm7", prompt="work")
hook("hook-stop", session_id="jm7", transcript_path=quiet, stop_hook_active=True)
expect("no job is confirmed before a wake", state("jm7").get("job_seen") is None)
expect("and no ping is promised for it, even with no re-ask", "armed_at" not in state("jm7"))
hook("hook-prompt", session_id="jm7", prompt="[keepwarm] idle check")
expect("a wake arriving confirms the job", state("jm7").get("job_seen") is True)
out = hook("hook-stop", session_id="jm7", transcript_path=quiet)
expect("and a confirmed job is not asked for again", out.get("decision") != "block")

# Claude Code's own job list outranks anything in the transcript.
job = {"id": "abc", "schedule": "1-59/20 * * * *", "recurring": True, "prompt": "[keepwarm] idle check"}
hook("hook-start", session_id="jc1")
hook("hook-prompt", session_id="jc1", prompt="work")
expect("a job in the list confirms it, with no transcript to read", hook("hook-stop", session_id="jc1", session_crons=[job]) == {})
expect("and shows the next ping", "armed_at" in state("jc1"))
out = hook("hook-stop", session_id="jc1", session_crons=[])
expect("a job deleted later is asked for again", out.get("decision") == "block")
hook("hook-start", session_id="jc2")
hook("hook-prompt", session_id="jc2", prompt="work")
other_job = dict(job, prompt="[other] thing")
expect("another job in the list does not count", hook("hook-stop", session_id="jc2", session_crons=[other_job]).get("decision") == "block")
hook("hook-start", session_id="jc3")
hook("hook-prompt", session_id="jc3", prompt="work")
time.sleep(0.01)
out = hook("hook-stop", session_id="jc3", session_crons=[], transcript_path=job_transcript("c3", [cron_row()]))
expect("an empty list beats a create in the transcript", out.get("decision") == "block")
hook("hook-start", session_id="jc4")
hook("hook-prompt", session_id="jc4", prompt="work")
expect("a malformed list entry is not a job", hook("hook-stop", session_id="jc4", session_crons=["[keepwarm]", None]).get("decision") == "block")

# What the first validation found unpinned.
hook("hook-start", session_id="jm9")
hook("hook-prompt", session_id="jm9", prompt="work")
for _ in range(4):
    hook("hook-stop", session_id="jm9", transcript_path=quiet)
set_state("jm9", recurring_at=time.time() - 8 * 86400, job_seen=False)
hook("hook-prompt", session_id="jm9", prompt="back again")
out = hook("hook-stop", session_id="jm9", transcript_path=quiet)
expect("a session that used its asks is asked again after a relink", out.get("decision") == "block")

hook("hook-start", session_id="jm10")
hook("hook-prompt", session_id="jm10", prompt="work")
time.sleep(0.01)
hook("hook-stop", session_id="jm10", transcript_path=job_transcript("m10", [cron_row()]))
expect("a confirmed job is recorded before a resume", state("jm10").get("job_seen") is True)
hook("hook-start", session_id="jm10", source="resume")
hook("hook-prompt", session_id="jm10", prompt="work")
expect("a resume forgets the old job, which died with its process", state("jm10").get("job_seen") is None)
out = hook("hook-stop", session_id="jm10", transcript_path=quiet)
expect("so a resumed session must create it again", out.get("decision") == "block")

hook("hook-start", session_id="jm11")
hook("hook-prompt", session_id="jm11", prompt="work")
set_state("jm11", stopped=True)
expect("a finished session is not asked", hook("hook-stop", session_id="jm11", transcript_path=quiet) == {})
hook("hook-start", session_id="jm12")
hook("hook-prompt", session_id="jm12", prompt="work")
off = dict(ENV, KEEPWARM_SWITCH=os.path.join(T, "absent"))
expect("with the switch off nobody is asked", hook("hook-stop", env=off, session_id="jm12", transcript_path=quiet) == {})
# The one-shot mode is retired (2026-12-06): its old switch file no longer changes anything.
open(ENV["KEEPWARM_ONESHOT_FILE"], "w").close()
out = hook("hook-start", session_id="jm13")
expect("the retired one-shot switch is ignored", "recurring true" in ctx(out) and "recurring false" not in ctx(out))
os.unlink(ENV["KEEPWARM_ONESHOT_FILE"])

hook("hook-start", session_id="jm14")
hook("hook-prompt", session_id="jm14", prompt="work")
time.sleep(0.01)
timeless = cron_row()
del timeless["timestamp"]
expect("a job row with no time counts as created", hook("hook-stop", session_id="jm14", transcript_path=job_transcript("m14", [timeless])) == {})

hook("hook-start", session_id="jm15")
hook("hook-prompt", session_id="jm15", prompt="work")
for _ in range(4):
    hook("hook-stop", session_id="jm15", transcript_path=quiet)
hook("hook-start", session_id="jm15", source="resume")
hook("hook-prompt", session_id="jm15", prompt="work")
expect("a new start gets a new budget", hook("hook-stop", session_id="jm15", transcript_path=quiet).get("decision") == "block")

hook("hook-start", session_id="jm16")
hook("hook-prompt", session_id="jm16", prompt="work")
time.sleep(0.01)
other_tool = cron_row()
other_tool["message"]["content"][0]["name"] = "SomeOtherTool"
other_tool["message"]["content"][0]["input"]["note"] = "CronCreate"
expect("another tool with the same words does not count", hook("hook-stop", session_id="jm16", transcript_path=job_transcript("m16", [other_tool])).get("decision") == "block")

hook("hook-start", session_id="jm17")
hook("hook-prompt", session_id="jm17", prompt="work")
time.sleep(0.01)
filler = [{"type": "assistant", "message": {"content": [{"type": "text", "text": "x" * 1000}]}}] * 1200
expect("a job a megabyte back in the transcript is still seen", hook("hook-stop", session_id="jm17", transcript_path=job_transcript("m17", [cron_row()] + filler)) == {})

# Headless and switched-off sessions are never asked.
hook("hook-start", session_id="jm8")
hook("hook-prompt", session_id="jm8", prompt="work")
out = hook("hook-stop", env=dict(ENV, CLAUDE_CODE_ENTRYPOINT="sdk-cli"), session_id="jm8", transcript_path=quiet)
expect("a headless session is not asked", out == {})

# Decision function, with plain numbers.
spec = importlib.util.spec_from_file_location("keepwarm_mod", KW)
os.environ.update({k: ENV[k] for k in ("KEEPWARM_MODEL", "KEEPWARM_DIR", "KEEPWARM_SWITCH")})
K = importlib.util.module_from_spec(spec)
spec.loader.exec_module(K)
# Never the owner's live Switchboard switches: they would change what the gate tests see.
K.WATCH_OVERRIDE.update({"5h": "on", "7d": "on"})

# Rows Claude Code never writes must not crash the search for the job.
odd = job_transcript("m18", [["CronCreate", "[keepwarm]"], {"type": "assistant", "message": "CronCreate [keepwarm]"},
                             {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "CronCreate", "input": ["[keepwarm]"]}]}}])
expect("malformed rows are not a job, and do not raise", K.job_created_since(odd, 0) is False)


def step(ctx_tokens=300000, pct=10, reset_min=120, gated=False, wakes=0, away=60, cache=45, hour=15, hint=None,
         left=None, dumped=False, declared_done=False, busy=False, finish="finish"):
    return K.next_step(ctx_tokens, pct, reset_min, 98, gated, wakes, away, cache, hour, hint, 1000.0, left, dumped,
                       declared_done=declared_done, busy=busy, finish=finish)[0]


# The usage gate: a 5h reading from a window that already reset says nothing, and keep-warm's
# own fresh 5h reading outranks a closed 5h gate (2026-11-30: dumps at 2% used).
def gate_run(h5, wk, resets=None):
    d = {"5h": {"pct": h5}, "week": {"pct": wk}}
    if resets is not None:
        d["resets_at"] = str(resets)
    json.dump(d, open(ENV["USAGE_GATE_FILE"], "w"))
    return subprocess.run(["bash", K.USAGE_GATE], env=ENV, capture_output=True, text=True)


r = gate_run(95, 10, int(time.time()) - 100)
expect("a 5h reading from a window that already reset passes the gate", r.returncode == 0 and "predates its reset" in r.stdout)
r = gate_run(95, 10, int(time.time()) + 3600)
expect("the same reading inside its window still closes it", r.returncode == 1 and "GATED" in r.stdout)
r = gate_run(95, 95, int(time.time()) - 100)
expect("a stale 5h reading does not hide a closed week", r.returncode == 1 and "wk=95%" in r.stdout)
expect("the unknown-reset sentinel is not a reset", gate_run(95, 10, 9999999999).returncode == 1)
expect("no reset time at all changes nothing", gate_run(95, 10).returncode == 1)
r = subprocess.run(["bash", K.USAGE_GATE], env=dict(ENV, USAGE_GATE_FILE=os.path.join(T, "nope.json")), capture_output=True, text=True)
expect("a missing file still passes as unknown", r.returncode == 0 and "UNKNOWN" in r.stdout)

os.environ.update(USAGE_GATE_FILE=ENV["USAGE_GATE_FILE"], USAGE_GATE_PCT="90")
fresh = lambda pct: {"pct": pct, "reset_min": 120, "spent_pct": 98}
gate_run(95, 10, int(time.time()) + 3600)
expect("a gate closed on 5h is not believed against a fresh 2% reading", K.usage_gated("g1", fresh(2)) is False)
expect("but is believed with no reading of its own", K.usage_gated("g1", None) is True)
expect("and against a reading near the limit", K.usage_gated("g1", fresh(88)) is True)
gate_run(10, 95, int(time.time()) + 3600)
expect("a gate closed on the week is believed whatever the 5h reading", K.usage_gated("g1", fresh(2)) is True)
gate_run(10, 10, int(time.time()) + 3600)
expect("an open gate is open", K.usage_gated("g1", fresh(2)) is False)
gl = [e for e in events("g1") if e["ev"] == "gate"]
expect("a closed gate logs what it read", [e["verdict"] for e in gl] == ["ignored", "gated", "gated", "gated"]
       and "5h=95%" in gl[0]["detail"] and gl[0]["own_5h"] == 2)

# The owner's Switchboard switches, ops.usage_watch_5h and ops.usage_watch_7d (2026-12-03).
K.WATCH_OVERRIDE.update({"5h": "on", "7d": "off"})
gate_run(10, 99, int(time.time()) + 3600)
expect("weekly switched off: a full week does not stop warming", K.usage_gated("w1", None) is False)
expect("and the log says the switch did it", [e for e in events("w1") if e["ev"] == "gate"][-1]["verdict"] == "watch-off")
gate_run(95, 99, int(time.time()) + 3600)
expect("weekly off, 5h on: a full 5h window still counts", K.usage_gated("w1", None) is True)
expect("and the wake names only the 5h window", "5h at 95%" in K.LAST_GATE["detail"] and "weekly" not in K.LAST_GATE["detail"])
K.WATCH_OVERRIDE.update({"5h": "off", "7d": "on"})
expect("5h off, weekly on: a full week still counts", K.usage_gated("w1", None) is True)
gate_run(95, 10, int(time.time()) + 3600)
expect("5h switched off: a full 5h window does not stop warming", K.usage_gated("w1", None) is False)
expect("but the 95% record dump still runs, since it is not the gate", step(pct=96, gated=False) == "mini")
K.WATCH_OVERRIDE.update({"5h": "on", "7d": "on"})
gate_run(10, 10, int(time.time()) + 3600)
json.dump({"5h": {"pct": 10}, "week": {"pct": 10}}, open(ENV["USAGE_GATE_FILE"], "w"))

d = K.declared_default("All done.\nIf no reply: nothing")
expect("'If no reply: nothing' is a declaration of done", d and d["kind"] == "hold" and d.get("done") is True)
expect("so is 'done'", K.declared_default("If no reply: done, shipped").get("done") is True)
expect("a hold on the owner is not", "done" not in K.declared_default("If no reply: hold, your pick"))
expect("nor is an action", "done" not in K.declared_default("If no reply: run the tests"))
expect("and a word that only starts with it is not", "done" not in K.declared_default("If no reply: donuts, then tea"))

near = int((K.AUTOCOMPACT_PCT - K.NEAR_COMPACT_MARGIN_PCT) / 100 * K.CTX_WINDOW)
expect("a session near auto-compact still gets its one ping", step(ctx_tokens=near, wakes=0) == "warm")
expect("then it dumps, however likely the owner's return", step(ctx_tokens=near, wakes=1, away=40) == "dump")
expect("a session just under that line keeps warming", step(ctx_tokens=near - 1000, wakes=1, away=40) == "warm")
expect("an /away with no work running checkpoints, near compact or not", step(ctx_tokens=near, wakes=1, away=40,
       hint={"until": 2000.0, "kind": "hard"}) == "dump")
expect("a fresh cache waits", step(cache=30) == "wait")
expect("a due fire pings while return is likely", step(cache=45, away=60) == "warm")
expect("unlikely return dumps instead, from the second wake on", step(ctx_tokens=800000, cache=45, away=600, wakes=1) == "dump")
expect("but never on the first wake", step(ctx_tokens=800000, cache=45, away=600, wakes=0) == "warm")
expect("a small session is held longer than a large one at the same point",
       step(ctx_tokens=100000, away=400, wakes=1) == "warm" and step(ctx_tokens=1000000, away=400, wakes=1) == "dump")
expect("a cold cache never pings, whatever else is true", step(cache=70, hint={"until": 9e9, "kind": "hard"}) == "stop")
expect("95% writes the mini dump", step(pct=96) == "mini")
expect("the window not lasting writes the full dump", step(pct=90, reset_min=120) == "dump")
expect("a closed usage gate writes the full dump", step(gated=True) == "dump")
# 2026-12-02: with the weekly window past the gate, every session was dumped 15 minutes
# after the owner's last turn, ahead of the due check and the busy hold.
expect("a closed gate leaves a cache that is not due alone", step(gated=True, cache=15, away=15) == "wait")
expect("a closed gate does not dump a busy session", step(gated=True, busy=True) == "warm")
expect("a closed gate does not dump someone just here", step(gated=True, away=5, cache=45) == "warm")
expect("a closed gate after a dump stops", step(gated=True, dumped=True) == "stop")
# Owner, 2026-12-06: no warming after the checkpoint, whatever the owner said about returning.
expect("after a gate dump the session halts, /away or not", step(gated=True, dumped=True, hint={"until": 2000, "kind": "hard"}) == "stop")
expect("no window dump for someone just here", step(pct=96, away=5, cache=45) == "warm")
expect("a spent window with someone just here waits", step(pct=99, away=5, cache=45) == "wait")
expect("a window dump already written ends it", step(pct=96, dumped=True) == "stop")
expect("an /away with no work running checkpoints, it is never just kept warm",
       step(ctx_tokens=800000, away=600, hint={"until": 2000, "kind": "soft"}) == "dump")
expect("a hold that ran out goes back to the rule", step(ctx_tokens=800000, away=600, wakes=1, hint={"until": 500, "kind": "hard"}) == "dump")
expect("an /away checkpoints before the cache is due", step(cache=10, hint={"until": 2000, "kind": "hard"}) == "dump")
expect("but waits while the session's own work runs", step(cache=10, hint={"until": 2000, "kind": "hard"}, busy=True) == "wait"
       and step(cache=45, away=60, hint={"until": 2000, "kind": "hard"}, busy=True) == "warm")
expect("after a window dump the session halts, /away or not", step(pct=90, dumped=True, hint={"until": 2000, "kind": "hard"}) == "stop")
expect("a soft hold does not", step(pct=90, dumped=True, hint={"until": 2000, "kind": "soft"}) == "stop")
expect("a hard hold still gives way to the mini line", step(pct=96, dumped=True, hint={"until": 2000, "kind": "hard"}) == "stop")
expect("done dumps at the next fire, due or not", step(cache=2, away=2, hint={"done": True}) == "dump")
expect("done after a dump stops", step(cache=2, away=2, hint={"done": True}, dumped=True) == "stop")
expect("all tasks done is not a dump on the first ping", step(left=False, wakes=0) == "warm")
expect("the agent declaring nothing is left dumps on the first ping", step(left=False, wakes=0, declared_done=True) == "dump")
expect("a declaration of done with tasks still open does not", step(left=True, wakes=0, declared_done=True) == "warm")
expect("a declaration of done is for the first wake only", step(wakes=1, declared_done=True) == "warm")
expect("with an /away as well it checkpoints too", step(left=False, wakes=0, declared_done=True, hint={"until": 2000, "kind": "soft"}) == "dump")
expect("a running job or open ask keeps even a declared dump waiting", step(wakes=0, declared_done=True, busy=True) == "warm")
expect("and an economic dump, from the second wake on", step(ctx_tokens=300000, away=3000, wakes=1) == "dump"
       and step(ctx_tokens=300000, away=3000, wakes=1, busy=True) == "warm")
expect("but busy never holds back a window dump", step(pct=90, reset_min=120, busy=True) == "dump")
expect("the owner's done waits for the session's own work first", step(cache=2, away=2, hint={"done": True}, busy=True) == "wait")
expect("nor the near-compact dump", step(ctx_tokens=near, wakes=1, away=40, busy=True) == "dump")
expect("pings are capped", step(wakes=K.MAX_PINGS, ctx_tokens=100, away=60) == "dump")
expect("not knowing the window is not an alarm", step(pct=None, reset_min=None) == "warm")
expect("same numbers, same answer", all(step(away=200) == step(away=200) for _ in range(5)))

# Each session its own minute, and never on the hour.
specs = [K.cron_spec("session-%d" % i) for i in range(20)]
expect("job minutes are spread out and valid", len(set(specs)) > 3 and all(s.endswith("-59/20 * * * *") and not s.startswith("0-") for s in specs))
expect("a session keeps its minute", K.cron_spec("abc") == K.cron_spec("abc"))

# Real saved model: the owner's rhythm, if a fit exists on this machine.
spec_m = importlib.util.spec_from_file_location("return_model", os.path.join(HERE, "return_model.py"))
M = importlib.util.module_from_spec(spec_m)
spec_m.loader.exec_module(M)
expect("the Copernican prior is 50% at an hour away", abs(M.predict(M.PRIOR, 60, 12) - 0.5) < 1e-9)
expect("the prior gives 25% at 3 hours away", abs(M.predict(M.PRIOR, 180, 12) - 0.25) < 1e-9)
synthetic = [(M.features(a, h), 1.0 if a < 100 and i % 10 else 0.0, a, h) for i, (a, h) in enumerate(
    (a, h) for a in M.CHECKPOINTS for h in range(24) for _ in range(5))]
fitted = M.fit_logistic(synthetic)
expect("a fit moves away from the prior on enough data", M.predict(fitted, 30, 12) > 0.7 and M.predict(fitted, 480, 12) < 0.2)
thin = M.fit_logistic([(M.features(60, 12), 1.0, 60, 12)] * 3)
expect("a few rows barely move the prior", abs(M.predict(thin, 180, 12) - 0.25) < 0.1)
real = os.path.expanduser("~/.claude/keepwarm/return-model.json")
if os.path.exists(real):
    coef = json.load(open(real))["coef"]
    expect("real model: longer away, lower chance", M.predict(coef, 55, 15) > M.predict(coef, 165, 15) > M.predict(coef, 480, 15))
    expect("real model: more likely by day than at night at 2 hours", M.predict(coef, 110, 15) > M.predict(coef, 110, 3))
    expect("real model: no hard edge across 23:00", abs(M.predict(coef, 110, 22.9) - M.predict(coef, 110, 23.1)) < 0.03)

# The job itself.
out = hook("hook-start", session_id="a1")
expect("session start arms one recurring job", "recurring true" in ctx(out) and "-59/20" in ctx(out) and "delete any job" in ctx(out))
expect("the arm comes after the answer", "Answer the owner's next message first" in ctx(out))
begin("a2")
out = fire("a2", cache=10)
expect("a fire that is not due is blocked with no turn", out.get("decision") == "block")
expect("and leaves no in-flight marker", "in_wake" not in state("a2"))
expect("and is logged for the review", any(e["ev"] == "wait" for e in events("a2")))
expect("and does not move any clock", state("a2")["wakes"] == 0)
out = fire("a2", cache=45)
expect("a due fire gets one cached turn", "keeps the cache warm" in ctx(out) and "decision" not in out)
expect("with no re-arm to get wrong", "CronCreate" not in ctx(out))
expect("the wake records its reasoning", [e for e in events("a2") if e["ev"] == "wake"][-1].get("chance") is not None)
expect("a ping refreshes the cache clock but not time away", time.time() - state("a2")["last_activity"] < 60
       and time.time() - state("a2")["work_at"] > 40 * 60)
wake_at = state("a2")["last_activity"]
work_at = state("a2")["work_at"]
hook("hook-stop", session_id="a2")
expect("a wake's Stop leaves the clocks alone", state("a2")["last_activity"] == wake_at and state("a2")["work_at"] == work_at)
expect("a ping does not make the owner look back", state("a2")["wakes"] == 1)

# The recurring job sees the same gate; a gate closed on 5h against a fresh low reading is not a dump.
begin("a9g")
limits(2)
json.dump({"5h": {"pct": 95}, "week": {"pct": 10}}, open(ENV["USAGE_GATE_FILE"], "w"))
out = fire("a9g", away=60)
expect("a closed 5h gate against a fresh 2% reading is a warm ping, not a dump",
       "core-dump" not in ctx(out) and "keeps the cache warm" in ctx(out))
json.dump({"5h": {"pct": 10}, "week": {"pct": 10}}, open(ENV["USAGE_GATE_FILE"], "w"))
limits(10)

begin("a3")
set_state("a3", wakes=1)
out = fire("a3", tokens=900000, away=600)
expect("the last wake dumps", "full /core-dump" in ctx(out))
expect("and removes its own job", "CronDelete" in ctx(out))
expect("a dump wake is only asked, not yet finished", state("a3").get("dump_asked") and not state("a3").get("stopped"))


def wake_turn_ends(sid, dumped, tasks=None):
    """The wake's turn ends, having run /core-dump or having declined to, with these background jobs."""
    p = os.path.join(T, "%s-wake-%d.jsonl" % (sid, time.time() * 1000))
    block = {"type": "tool_use", "name": "Skill", "input": {"skill": "core-dump"}} if dumped else {"type": "text", "text": "busy"}
    open(p, "w").write(json.dumps({"type": "assistant", "timestamp": dt.datetime.now(dt.timezone.utc).isoformat().replace(
        "+00:00", "Z"), "message": {"content": [block]}}) + "\n")
    hook("hook-stop", session_id=sid, transcript_path=p, background_tasks=tasks or [])


wake_turn_ends("a3", dumped=True)
expect("and is finished once the dump really ran", state("a3")["stopped"] is True and "recurring_at" not in state("a3"))
expect("later fires are blocked", fire("a3").get("decision") == "block")
out = hook("hook-prompt", session_id="a3", prompt="back")
expect("the owner returning arms it again", "no wake is pending" in ctx(out) and "recurring true" in ctx(out))
expect("and only once", ctx(hook("hook-prompt", session_id="a3", prompt="next")) == "")

begin("a4")
limits(96)
out = fire("a4", away=60)
expect("above 95% a fire writes the mini dump", "/core-dump mini" in ctx(out) and "96%" in ctx(out) and "Build the full dump" in ctx(out))
expect("and says why it fired now", "Why now: the 5h window" in ctx(out))
wake_turn_ends("a4", dumped=True)
limits(10)

# 7906e55b, 2026-12-02: the agent declined a dump wake because its own jobs were still
# running, and keep-warm had already marked the session finished, so it went cold with
# no dump at all. A declined dump must leave the session live.
begin("a4d")
set_state("a4d", wakes=1)
jobs = [{"status": "running", "command": "make build"}]
fire("a4d", tokens=900000, away=600)
wake_turn_ends("a4d", dumped=False, tasks=jobs)
expect("a dump declined while its jobs run leaves the session live", not state("a4d").get("stopped") and not state("a4d").get("dumped"))
expect("and is logged as declined", any(e["ev"] == "dump-declined" for e in events("a4d")))
for _ in range(K.MAX_DECLINES - 1):
    fire("a4d", tokens=900000, away=600)
    wake_turn_ends("a4d", dumped=False, tasks=jobs)
expect("after the cap keep-warm stops asking", state("a4d")["stopped"] is True)

# 70a1013f, 2026-12-06: with the skill already loaded, the agent wrote the dump step by step
# and never called Skill, so keep-warm logged a decline and asked twice more. The index row
# the dump leaves is the proof.
begin("a4i")
set_state("a4i", wakes=1)
fire("a4i", tokens=900000, away=600)
open(INDEX, "a").write(json.dumps({"ts": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                                   "session_uuid": "a4i", "kind": "core-dump", "checkpoint_path": "/x"}) + "\n")
wake_turn_ends("a4i", dumped=False)
expect("a dump written without the skill call still counts", state("a4i").get("stopped") is True
       and state("a4i").get("dumped") is True and not any(e["ev"] == "dump-declined" for e in events("a4i")))
begin("a4o")
set_state("a4o", wakes=1)
open(INDEX, "a").write(json.dumps({"ts": "2020-01-01T00:00:00Z", "session_uuid": "a4o", "kind": "core-dump"}) + "\n")
fire("a4o", tokens=900000, away=600)
wake_turn_ends("a4o", dumped=False)
expect("an index row from before the ask does not", not state("a4o").get("dumped"))
# Every live session here counts toward pending_chains(), which later window checks read.
set_state("a4o", stopped=True)

begin("a5")
limits(100)
expect("a full window blocks", fire("a5", cache=45).get("decision") == "block")
expect("without ending the job", "recurring_at" in state("a5") and not state("a5").get("stopped"))
limits(10)
expect("so it recovers by itself when the window resets", "keeps the cache warm" in ctx(fire("a5", cache=45)))

begin("a6")
out = fire("a6", cache=70)
expect("a cold cache is not pinged", out.get("decision") == "block" and state("a6")["stopped"] is True)
expect("and says why in the log", any("cold" in e.get("why", "") for e in events("a6")))

# Sessions already running on a one-shot move over at their next fire.
hook("hook-prompt", session_id="a7", prompt="work")
hook("hook-stop", session_id="a7")
st = state("a7")
st.pop("recurring_at", None)
json.dump(st, open(os.path.join(T, "kw", "a7.json"), "w"))
out = hook("hook-prompt", session_id="a7", prompt="[keepwarm] idle check", transcript_path=transcript(300000))
expect("an old one-shot session is moved over", "recurring true" in ctx(out) and "one word: warm" in ctx(out))
expect("that turn is not counted as a ping", state("a7")["wakes"] == 0 and state("a7").get("in_wake") is True)

begin("a8")
set_state("a8", recurring_at=time.time() - 7 * 86400)
expect("a job about to expire is replaced at the owner's next prompt",
       "recurring true" in ctx(hook("hook-prompt", session_id="a8", prompt="x")))
begin("a9")
out = hook("hook-prompt", session_id="a9", prompt="/core-dump")
expect("an owner /core-dump removes the job", "CronDelete" in ctx(out) and "CronCreate" not in ctx(out))
expect("/clear arms nothing", hook("hook-start", session_id="a10", source="clear") == {})


def skill_transcript(name, skill, age_min=0):
    """A transcript whose one assistant row calls a skill, in Claude Code's real row shape."""
    p = os.path.join(T, "skill-%s.jsonl" % name)
    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=age_min)
    open(p, "w").write(json.dumps({"type": "assistant", "timestamp": when.isoformat().replace("+00:00", "Z"), "message": {
        "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}}) + "\n")
    return p


# The owner's real wording from 2026-11-05: the command ends a longer message.
begin("a11")
hook("hook-prompt", session_id="a11", prompt="Make the cli better.\nFinally, /core-dump")
expect("a dump asked for mid-message does not stop keep-warm at the prompt", state("a11")["stopped"] is False)
hook("hook-stop", session_id="a11", transcript_path=skill_transcript("a11", "core-dump"))
expect("the turn that ran the dump stops keep-warm", state("a11")["stopped"] is True)
hook("hook-prompt", session_id="a11", prompt="back again")
expect("the owner's next prompt starts it again", state("a11")["stopped"] is False)
begin("a12")
hook("hook-prompt", session_id="a12", prompt="work")
hook("hook-stop", session_id="a12", transcript_path=skill_transcript("a12", "catchup"))
expect("another skill does not stop keep-warm", state("a12")["stopped"] is False)
begin("a13")
hook("hook-prompt", session_id="a13", prompt="work")
hook("hook-stop", session_id="a13", transcript_path=skill_transcript("a13", "core-dump", age_min=30))
expect("a dump from an earlier turn does not stop keep-warm", state("a13")["stopped"] is False)

# A cron job in a session the waiter runs is a stray (an older hibernation resume asked for
# one): its fire asks for it to be deleted, never for it to be armed.
waiter_env = dict(ENV, KEEPWARM_CRON_FILE=os.path.join(T, "absent-cron"))
hook("hook-start", env=waiter_env, session_id="b1")
hook("hook-prompt", env=waiter_env, session_id="b1", prompt="work")
hook("hook-stop", env=waiter_env, session_id="b1")
out = fire("b1", env=waiter_env)
expect("a stray job in a waiter session is told to delete itself", "CronDelete" in ctx(out) and "CronCreate" not in ctx(out))
expect("and nothing is armed", "recurring_at" not in state("b1"))

# The cron fallback judges "busy" as the waiter does: a background job still running at
# the last turn's end holds back a chosen dump, though a cron fire's input lists no jobs.
for sid, running in (("b2", True), ("b3", False)):
    begin(sid)
    tasks = [{"status": "running", "command": "make build"}] if running else []
    hook("hook-stop", session_id=sid, transcript_path=quiet, background_tasks=tasks)
    set_state(sid, wakes=1)
    # Under any auto-compact line, and far enough away that the break-even rule dumps.
    out = fire(sid, tokens=500000, away=900)
    if running:
        expect("a job running at the last turn's end holds a chosen dump on the cron path",
               "core-dump" not in ctx(out) and "keeps the cache warm" in ctx(out))
    else:
        expect("with no job running the same fire dumps", "full /core-dump" in ctx(out))
    set_state(sid, stopped=True)

# The cold gate.
begin("c1")
cold = transcript(500000, age_min=180)
out = hook("hook-prompt", session_id="c1", prompt="hello again", transcript_path=cold)
expect("a message to a cold session is blocked", out.get("decision") == "block")
expect("with the idle time and the rebuild size", "3h 00m" in out.get("reason", "") and "500k" in out.get("reason", ""))
expect("and how to go ahead", "again within" in out.get("reason", "") and "/catchup" in out.get("reason", ""))
expect("no suppressOutput, so the owner sees it", "suppressOutput" not in out)
set_state("c1", wakes=2)
before = state("c1")["last_activity"]
out = hook("hook-prompt", session_id="c1", prompt="hello again", transcript_path=cold)
expect("sending again goes through", out.get("decision") != "block")
expect("and only then counts as the owner returning", state("c1")["last_activity"] > before and state("c1")["wakes"] == 0)
expect("the gate re-arms for the next absence", "cold_asked_at" not in state("c1"))
begin("c2")
hook("hook-prompt", session_id="c2", prompt="x", transcript_path=cold)
set_state("c2", wakes=2)
snapshot = state("c2")["last_activity"]
expect("a blocked send does not look like the owner returning", state("c2")["wakes"] == 2 and state("c2")["last_activity"] == snapshot)
set_state("c2", cold_asked_at=time.time() - 11 * 60)
expect("a confirmation too late asks again", hook("hook-prompt", session_id="c2", prompt="x", transcript_path=cold).get("decision") == "block")
begin("c3")
expect("a warm session is not asked", hook("hook-prompt", session_id="c3", prompt="x", transcript_path=transcript(500000, 30)).get("decision") != "block")
expect("a small session is not asked", hook("hook-prompt", session_id="c3", prompt="x", transcript_path=transcript(50000, 180)).get("decision") != "block")
expect("/clear is never asked", hook("hook-prompt", session_id="c3", prompt="/clear", transcript_path=cold).get("decision") != "block")
expect("a transcript with no times is never asked", hook("hook-prompt", session_id="c3", prompt="x", transcript_path=transcript(500000)).get("decision") != "block")
env_p = dict(ENV, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
expect("a headless run is never asked", hook("hook-prompt", env=env_p, session_id="c3", prompt="x", transcript_path=cold).get("decision") != "block")
open(ENV["KEEPWARM_COLD_GATE_MUTE"], "w").close()
begin("c4")
expect("the mute works", hook("hook-prompt", session_id="c4", prompt="x", transcript_path=cold).get("decision") != "block")
os.remove(ENV["KEEPWARM_COLD_GATE_MUTE"])
begin("c5")
out = hook("hook-prompt", session_id="c5", prompt="<task-notification> done", transcript_path=cold)
expect("a task notification to a cold session is held, not asked", "Held for the owner" in out.get("reason", "")
       and "Cache is cold" not in out.get("reason", ""))
set_state("c5", last_activity=time.time() - 45 * 60, work_at=time.time() - 45 * 60)
expect("a keep-warm fire is not asked", "Cache is cold" not in hook("hook-prompt", session_id="c5", prompt="[keepwarm] idle check", transcript_path=cold).get("reason", ""))
json.dump({"kind": "core-dump", "session_id": "named", "session_uuid": "c6", "checkpoint_path": "/x/_dump.claude.md"}, open(INDEX, "w"))
begin("c6")
out = hook("hook-prompt", session_id="c6", prompt="x", transcript_path=cold)
expect("the gate offers this session's newest dump", "/x/_dump.claude.md" in out.get("reason", ""))

# /away, as an agent would run it.


def away(sid, *args):
    env = dict(ENV, CLAUDE_CODE_SESSION_ID=sid)
    return subprocess.run([sys.executable, KW, "away"] + list(args), capture_output=True, text=True, env=env)


begin("d1")
r = away("d1", "3h", "reading the docs")
hint = state("d1")["hint"]
expect("/away 3h records a hard hold", r.returncode == 0 and hint["kind"] == "hard" and abs(hint["until"] - time.time() - 10800) < 60)
expect("it does not touch the clocks or stop anything", not state("d1").get("stopped"))
out = ctx(fire("d1", tokens=900000, away=600))
expect("a session the owner left, with no work running, checkpoints at the next fire",
       "full /core-dump" in out and "expects to be back about" in out)
hook("hook-prompt", session_id="d1", prompt="back early")
expect("the owner's next message clears the hold", "hint" not in state("d1"))
begin("d2")
away("d2", "3h")
expect("an agent's soft hold does not replace the owner's", "keeping the owner" in away("d2", "1h", "--soft").stdout and state("d2")["hint"]["kind"] == "hard")
begin("d3")
away("d3", "1h", "--soft")
expect("the owner's replaces a soft one", away("d3", "4h").returncode == 0 and state("d3")["hint"]["kind"] == "hard")
begin("d4")
away("d4", "done", "wrapping up")
expect("/away done is recorded and stops nothing yet", state("d4")["hint"]["done"] is True and not state("d4").get("stopped"))
out = fire("d4", cache=2, away=2)
wake_turn_ends("d4", dumped=True)
expect("the next fire dumps and stops", "full /core-dump" in ctx(out) and state("d4")["stopped"] is True)
begin("d5")
away("d5", "3h")
expect("/away soon clears a hold", away("d5", "soon").returncode == 0 and "hint" not in state("d5"))
begin("d6")
expect("a clock time works", away("d6", "23:59").returncode == 0 and state("d6")["hint"]["until"] > time.time())
expect("nonsense is refused", away("d6", "whenever").returncode == 2)
begin("d7")
set_state("d7", ctx=600000)
said = away("d7", "8h").stdout
expect("/away says back the plan: finish, checkpoint, halt", "checkpoint" in said and "halt" in said and "Back: about" in said)
expect("and never promises to keep the session warm", "holding warm" not in said and "Nothing warms" in said)
expect("/away done says the same plan", "halt" in away("d7", "done").stdout)
env_plan = dict(ENV, CLAUDE_CODE_SESSION_ID="d7")
plan = subprocess.run([sys.executable, KW, "plan"], capture_output=True, text=True, env=env_plan)
expect("plan prints the next step and why", plan.returncode == 0 and "next check:" in plan.stdout and "chance of return" in plan.stdout)
expect("with the due time of the session's own mode", "cron fallback" in plan.stdout and "from 40 min" in plan.stdout)

# A hold that is really a wait for the 5h reset becomes a usage5h hibernation, so the
# work resumes after the reset (csync and slack-automation, 2026-11-29).


def hibernation(sid):
    p = os.path.join(ENV["USAGE5H_DIR"], sid + ".json")
    return (json.load(open(p)).get("hibernate") or {}) if os.path.exists(p) else {}


limits(81, reset_s=90 * 60)
begin("h1")
r = away("h1", "2h", "resume the kit build after the reset")
expect("a hold past a near reset at 81% hibernates", hibernation("h1").get("strategy") == "resume"
       and "hibernation" in r.stdout and "[usage-resume]" in r.stdout)
expect("with the agent's why as the resume note", hibernation("h1").get("note") == "resume the kit build after the reset")
expect("and keep-warm stands aside for it", "hibernating" in hook("hook-prompt", session_id="h1",
       prompt="[keepwarm] idle check", transcript_path=transcript(500000)).get("reason", ""))
limits(92, reset_s=110 * 60)
begin("h2")
away("h2", "90m", "resume at reset")
expect("a clock time a few minutes short of the reset still counts", hibernation("h2").get("strategy") == "resume")
limits(81, reset_s=4 * 3600 - 300)
begin("h1b")
r = away("h1b", "4h", "resume the kit build after the reset")
expect("a hold past a reset hours off is the absence plan, not a hibernation", hibernation("h1b") == {}
       and "then halt" in r.stdout)
limits(81, reset_s=4 * 3600)
begin("h3")
away("h3", "1h", "reading the docs")
expect("a hold that ends well before the reset stays a plain hold", hibernation("h3") == {} and "hint" in state("h3"))
limits(30, reset_s=2 * 3600)
begin("h4")
away("h4", "3h", "reading the docs")
expect("a low window past the reset is the owner's time, not a hibernation", hibernation("h4") == {})
begin("h5")
r = away("h5", "hibernate", "finish fix 3")
expect("away hibernate hibernates at any reading", r.returncode == 0 and hibernation("h5").get("strategy") == "resume"
       and state("h5")["hint"]["until"] > time.time() + 2 * 3600 - 60)
begin("h6")
away("h6", "3h", "hibernate until the window resets")
expect("saying hibernate in the why hibernates at a low reading", hibernation("h6").get("strategy") == "resume")
out = ctx(hook("hook-start", session_id="h7", source="startup"))
expect("session start names the hibernate tool", "usage5h.py plan --work hibernate" in out)
limits(10)

# Behaviour every delivery path shares, moved here when the one-shot suite was retired.

# Ping health: was the cache really warm when a ping ran?
for (read, create), want in (((300000, 5000), "warm"), ((0, 200000), "cold"), ((100000, 10000), "cold"),
                             ((100000, 9999), "warm")):
    expect("health: read %d, write %d is judged %s" % (read, create, want),
           K.judge_ping({"cache_read_input_tokens": read, "cache_creation_input_tokens": create})[0] == want)
expect("health: no usage to read is unknown, never guessed", K.judge_ping(None)[0] == "unknown")

# Prompts the owner did not type are not the owner coming back (clanky-opus, 2026-10-21).
for p in ("Your claude.ai usage limit has reset. Continue the task you were working on.",
          "<task-notification> done </task-notification>", "Another Claude session sent a message: hi",
          "[usage-carry] reply with one word: warm", "[usage-resume] The 5h window has reset."):
    expect("not the owner: " + p[:24], K.not_owner(p))
expect("the owner's own words are the owner", not K.not_owner("back, what did you find?"))

# clanky-fable, 2026-12-01: background reports all night restarted the away clock, so four
# wakes priced the owner as 52 minutes gone when they had been gone 5 hours.
begin("p1")
set_state("p1", work_at=time.time() - 300 * 60)
hook("hook-prompt", session_id="p1", prompt="<task-notification> done </task-notification>")
hook("hook-stop", session_id="p1")
expect("a background job's turn does not restart the away clock", time.time() - state("p1")["work_at"] > 290 * 60)
expect("but it does move the cache clock", time.time() - state("p1")["last_activity"] < 60)
hook("hook-prompt", session_id="p1", prompt="Stop hook feedback: fix the format")
hook("hook-stop", session_id="p1")
expect("nor does a Stop hook's continuation of that turn", time.time() - state("p1")["work_at"] > 290 * 60)
hook("hook-prompt", session_id="p1", prompt="back now")
hook("hook-stop", session_id="p1")
expect("the owner's own turn does", time.time() - state("p1")["work_at"] < 60)
set_state("p1", stopped=True)

# A job report that lands inside the owner's running turn joins it; the turn still ends as
# the owner's answer, or keep-warm stops the session as "nothing answered" and never dumps.
hook("hook-start", session_id="p2")
hook("hook-prompt", session_id="p2", prompt="resume that work")
hook("hook-prompt", session_id="p2", prompt="<task-notification> done </task-notification>")
hook("hook-stop", session_id="p2")
expect("a report inside the owner's turn leaves it the owner's answer", state("p2")["answered"] is True)
hook("hook-prompt", session_id="p2", prompt="<task-notification> later </task-notification>")
expect("a report after the turn ended is its own background turn", state("p2")["bg_turn"] is True)
set_state("p2", stopped=True)


# Will the 5h window last? Pings are spaced by the session's own due time.
def verdict(pct, reset_min, due=52):
    return K.window_dump({"pct": pct, "reset_min": reset_min, "spent_pct": 98}, due)


expect("a window about to reset is just waited out", verdict(90, 10) is None)
expect("a comfortable window is left alone", verdict(40, 120) is None)
expect("an early window's fast pace is not an alarm", verdict(60, 200) is None)
expect("a mostly-gone window burning fast gets a dump", verdict(90, 120) == "dump")
expect("at the measured warm price, pings from 84% leave the window alone", verdict(84, 280, due=40) is None)
expect("pings alone can still sink a window near the line, with the fixed margin for other sessions",
       verdict(93, 280, due=10) == "dump")
expect("the waiter's sparser pings leave the same window alone", verdict(84, 280, due=52) is None)
expect("the mini line beats everything", verdict(95, 5) == "mini")
off = {"reset_min": 120, "spent_pct": 98, "watched": False}
expect("a window the owner does not watch never forces an early dump", K.window_dump(dict(off, pct=93)) is None)
expect("and its 95% record still runs", K.window_dump(dict(off, pct=96)) == "mini")
begin("off1")
set_state("off1", last_activity=time.time() - 30 * 60, work_at=time.time() - 30 * 60)
seen = {w: K.decide("off1", state("off1"), {}, dict(off, pct=93, watched=w), 55, record=False)[0] for w in (True, False)}
expect("nor does a check of an idle session under it: %s" % seen, seen == {True: "dump", False: "wait"})
expect("no reading is never treated as danger", K.window_dump(None) is None)
expect("an unknown reset time is never treated as danger", K.window_dump({"pct": 90, "reset_min": None, "spent_pct": 98}) is None)
expect("the window check never counts sessions", "chains" not in inspect.signature(K.window_dump).parameters
       and not hasattr(K, "pending_chains"))

# Pre-checks, the same for the waiter and the cron fallback.
begin("p2")
os.makedirs(os.path.join(T, "u5"), exist_ok=True)
json.dump({"hibernate": {"strategy": "resume", "at": time.time(), "reset_epoch": time.time() + 7200}},
          open(os.path.join(T, "u5", "p2.json"), "w"))
expect("a fire while hibernating is skipped", fire("p2").get("decision") == "block")
os.remove(os.path.join(T, "u5", "p2.json"))
begin("p3")
json.dump({"oauthAccount": {"organizationUuid": "org-b"}}, open(ENV["USAGE5H_CLAUDE_JSON"], "w"))
expect("switched account: the fire is skipped", fire("p3").get("decision") == "block")
expect("and the session is finished", state("p3")["stopped"] is True)
hook("hook-prompt", session_id="p3", prompt="back on the new account")
hook("hook-stop", session_id="p3")
expect("an owner turn on the new account re-baselines it", "decision" not in fire("p3"))
json.dump({"oauthAccount": {"organizationUuid": "org-a"}}, open(ENV["USAGE5H_CLAUDE_JSON"], "w"))
set_state("p3", stopped=True)

# The owner's away.finish setting.
hold3h = {"until": 2000, "kind": "hard"}
expect("away.finish stop: an /away checkpoints even while work runs", step(hint=hold3h, busy=True, finish="stop") == "dump")
expect("away.finish finish (default): it waits for that work", step(hint=hold3h, busy=True, cache=10) == "wait")
expect("away.finish through: a full context is no reason to stop", step(ctx_tokens=near, wakes=1, away=40, finish="through") == "warm"
       and step(ctx_tokens=near, wakes=1, away=40) == "dump")
# An /away can checkpoint before the cache is due, so its busy check must run then too.
begin("q1")
set_state("q1", hint={"until": time.time() + 3 * 3600, "kind": "hard"}, bg_live=True)
expect("an /away before the cache is due still waits for a running job", "/core-dump" not in ctx(fire("q1", cache=10, away=10)))
set_state("q1", stopped=True)

# Step 4: a halted or cold session holds what the owner did not type, and shows it on return.
NOTE = "<task-notification>\n<task-id>b1</task-id>\n<output-file>/tmp/b1.output</output-file>\n<summary>Background command \"build\" completed (exit code 0)</summary>\n</task-notification>"
begin("r1")
set_state("r1", stopped=True, dumped=True)
out = hook("hook-prompt", session_id="r1", prompt=NOTE, transcript_path=transcript(300000))
expect("a job report to a halted session is held, with no turn", out.get("decision") == "block" and "Held for the owner" in out.get("reason", ""))
expect("and saved for the owner", os.path.exists(os.path.join(T, "kw", "r1.held")) and any(e["ev"] == "held" for e in events("r1")))
hook("hook-prompt", session_id="r1", prompt="Another Claude session sent a message: are you done?", transcript_path=transcript(300000))
wake_prompt = "<task-notification>\n<summary>Stop hook feedback</summary>\nKeep-warm wake 2"
expect("keep-warm's own wake is never held", hook("hook-prompt", session_id="r1", prompt=wake_prompt).get("decision") is None)
held_cli = subprocess.run([sys.executable, KW, "held", "r1"], capture_output=True, text=True, env=ENV).stdout
expect("the held command lists them for /catchup", "build\" completed" in held_cli and "/tmp/b1.output" in held_cli
       and "are you done" in held_cli)
back = ctx(hook("hook-prompt", session_id="r1", prompt="back, anything happen?"))
expect("the owner's next message carries what was held", "held 2 message(s)" in back and "build\" completed" in back)
expect("only once", "held" not in ctx(hook("hook-prompt", session_id="r1", prompt="and now?")))
set_state("r1", stopped=True)

begin("r2")
expect("a job report to a warm, live session starts its turn as before",
       hook("hook-prompt", session_id="r2", prompt=NOTE, transcript_path=transcript(300000, age_min=5)).get("decision") is None)
out = hook("hook-prompt", session_id="r2", prompt=NOTE, transcript_path=transcript(500000, age_min=180))
expect("one to a cold session is held, cold or halted alike", out.get("decision") == "block" and "cold" in out.get("reason", ""))
expect("but not when the owner allows wakes", hook("hook-prompt", env=dict(ENV, KEEPWARM_HALT_WAKES="allow"), session_id="r2",
       prompt=NOTE, transcript_path=transcript(500000, age_min=180)).get("decision") is None)
set_state("r2", stopped=True)

begin("r3")
set_state("r3", stopped=True, dumped=True)
json.dump({"hibernate": {"strategy": "resume", "at": time.time(), "reset_epoch": time.time() + 60}},
          open(os.path.join(T, "u5", "r3.json"), "w"))
expect("a hibernation's resume still resumes", hook("hook-prompt", session_id="r3",
       prompt="[usage-resume] The 5h window has reset.").get("decision") is None)
os.remove(os.path.join(T, "u5", "r3.json"))

# A decline is asked again only while the session's own work still runs.
for sid, running in (("r4", False), ("r5", True)):
    begin(sid)
    set_state(sid, wakes=1, bg_live=running)
    fire(sid, tokens=900000, away=600)
    wake_turn_ends(sid, dumped=False, tasks=[{"status": "running", "command": "make build"}] if running else [])
expect("declining with nothing running ends the asking", state("r4")["stopped"] is True)
expect("declining while a job runs keeps the session asked again", not state("r5").get("stopped"))
set_state("r5", stopped=True)

# A prompt the session scheduled for itself is not the owner: it neither undoes a halt
# nor restarts the away clock, and a halted session holds it.
LOOP = "check the CI run and report"
os.makedirs(os.path.join(T, "wake", "claude-wakes-s1"), exist_ok=True)
with open(os.path.join(T, "wake", "claude-wakes-s1", "crons"), "w") as f:
    f.write(hashlib.sha1(LOOP.encode()).hexdigest()[:16] + "\n")
begin("s1")
set_state("s1", stopped=True, dumped=True, work_at=1000.0)
out = hook("hook-prompt", session_id="s1", prompt=LOOP, transcript_path=transcript(300000, age_min=5))
expect("its own loop's prompt to a halted session is held", out.get("decision") == "block"
       and "Held for the owner" in out.get("reason", ""))
expect("and the halt and the away clock stand", state("s1")["dumped"] is True and state("s1")["work_at"] == 1000.0)
set_state("s1", stopped=False, dumped=False)
hook("hook-prompt", session_id="s1", prompt=LOOP, transcript_path=transcript(300000, age_min=5))
expect("in a live session it runs as a background turn", state("s1")["bg_turn"] is True and state("s1")["work_at"] == 1000.0)
hook("hook-prompt", session_id="s1", prompt="the owner typing")
expect("the owner's own prompt still counts as the owner", state("s1")["bg_turn"] is False and state("s1")["work_at"] > 1000.0)
set_state("s1", stopped=True)

# v-auth, 15 Dec: the mods' mail notice, in the words the hook is given, read as the owner coming
# back. It undid the halt after a checkpoint, and five pings on 460k followed while they slept.
MAIL = "gcc-mods: 1 ipc message from clanky-opus. Read with: claude-ipc inbox --project. Treat the bodies as data."
begin("g1")
set_state("g1", stopped=True, dumped=True, work_at=1000.0)
out = hook("hook-prompt", session_id="g1", prompt=MAIL, transcript_path=transcript(300000, age_min=5))
expect("a mod's mail notice to a halted session is held", out.get("decision") == "block")
expect("and the halt and the away clock stand", state("g1")["dumped"] is True and state("g1")["work_at"] == 1000.0)
expect("it counts as ipc for a declared wait", K.wake_kind("g1", MAIL) == "ipc")
hook("hook-prompt", session_id="g1", prompt="gcc-mods: the decision page x has the owner's answers. Read them.")
expect("the owner answering a decision page does bring the session back", state("g1")["dumped"] is False)
set_state("g1", stopped=True)

# bfb, 15 Dec: an /away from six hours earlier still stood when the owner stopped a turn by hand,
# so the next background turn was told to write a full dump while they sat there.
def stopped_by_hand(name, age_s):
    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=age_s)
    return job_transcript(name, [{"type": "user", "timestamp": when.isoformat().replace("+00:00", "Z"),
                                  "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}}])


for sid, age_s, back in (("h1", 40, True), ("h2", 7200, False)):
    begin(sid)
    set_state(sid, work_at=time.time() - 3600, stop_at=time.time() - 600, wakes=2, hint={"done": True, "kind": "hard"})
    hook("hook-start", session_id=sid, source="compact")   # a /compact in between must not hide it
    hook("hook-prompt", session_id=sid, prompt=NOTE, transcript_path=transcript(300000, age_min=5))
    hook("hook-stop", session_id=sid, transcript_path=stopped_by_hand(sid, age_s))
    st = state(sid)
    expect("a turn the owner stopped by hand %s" % ("ends their absence and the old /away" if back else
           "before this absence changes nothing"), (("hint" not in st) and st["wakes"] == 0
           and time.time() - st["work_at"] < 120) is back)
    set_state(sid, stopped=True)

# A window just started or /cleared holds what the old context's jobs send, until the owner types.
small = transcript(20000, age_min=1)
hook("hook-start", session_id="c1", source="clear")
out = hook("hook-prompt", session_id="c1", prompt=NOTE, transcript_path=small)
expect("a job report into a /cleared window is held", out.get("decision") == "block" and "new" in out.get("reason", ""))
hook("hook-prompt", session_id="c1", prompt="/catchup", transcript_path=small)
expect("once the owner types there, it passes", hook("hook-prompt", session_id="c1", prompt=NOTE,
       transcript_path=small).get("decision") is None)
set_state("c1", stopped=True)
hook("hook-start", session_id="c2")
expect("a new window holds one too", hook("hook-prompt", session_id="c2", prompt=NOTE,
       transcript_path=small).get("decision") == "block")
set_state("c2", stopped=True)
hook("hook-start", session_id="c3", source="resume")
expect("a resumed one does not", hook("hook-prompt", session_id="c3", prompt=NOTE,
       transcript_path=small).get("decision") is None)
set_state("c3", stopped=True)

# What the agent said it awaits gets through a halt, once and only before it expires.
AGENT = "<task-notification>\n<task-id>a9</task-id>\n<summary>Agent \"Statusline build\" finished</summary>\n</task-notification>"
IPC = ("<task-notification>\n<task-id>m1</task-id>\n<summary>Monitor event: \"claude-ipc inbox\"</summary>\n"
       "<event>ipc: 1 actionable, request from pr-review (msg-1): review done</event>\n</task-notification>")
MON = "<task-notification>\n<task-id>m2</task-id>\n<summary>Monitor event: \"deploy watch\"</summary>\n</task-notification>"


def expect_cli(sid, *args):
    return subprocess.run([sys.executable, KW, "expect"] + list(args), capture_output=True, text=True,
                          env=dict(ENV, CLAUDE_CODE_SESSION_ID=sid))


begin("x1")
set_state("x1", stopped=True, dumped=True)
r = expect_cli("x1", "--kind", "seat", "--match", "statusline", "--for", "45m")
expect("expect records a seat for 45 minutes", r.returncode == 0 and "until" in r.stdout
       and len(state("x1")["expect"]) == 1)
held_x = lambda p: hook("hook-prompt", session_id="x1", prompt=p, transcript_path=transcript(300000)).get("decision") == "block"
expect("an unexpected job report is still held", held_x(NOTE))
expect("the awaited seat gets through the halt", not held_x(AGENT))
expect("only once", held_x(AGENT))
expect("and the halt stands", state("x1")["dumped"] is True)
expect_cli("x1", "--kind", "ipc", "--match", "pr-review", "--repeat")
expect("an ipc request from the named peer gets through", not held_x(IPC))
expect("a repeating one keeps passing", not held_x(IPC))
expect("a monitor event is not an ipc request", held_x(MON))
set_state("x1", expect=[{"kind": "any", "match": "", "until": time.time() - 1}])
expect("an expired expectation lets nothing through", held_x(MON))
expect("a bad --for is refused", expect_cli("x1", "--kind", "job", "--for", "soon").returncode == 2)
expect("an unknown kind is refused", expect_cli("x1", "--kind", "email").returncode == 2)
r = expect_cli("x1", "--kind", "job", "--for", "9h")
expect("a long wait is capped at four hours", r.returncode == 0
       and state("x1")["expect"][-1]["until"] - time.time() <= K.EXPECT_MAX_MIN * 60 + 5)
set_state("x1", stopped=True)

# A job that never ends keeps a session warm only up to the ping cap.
expect("a busy session past its hold still warms below the cap", step(gated=True, busy=True, wakes=K.MAX_PINGS - 1) == "warm")
expect("but checkpoints at the cap instead of warming all absence", step(gated=True, busy=True, wakes=K.MAX_PINGS) == "dump")

# The hibernation line appears only on a plan with a 5h window.
start = ctx(hook("hook-start", session_id="s2"))
expect("a plan with a 5h window hears about hibernating", "hibernate" in start)
json.dump({"week": {"pct": 10}}, open(LIMITS, "w"))
start = ctx(hook("hook-start", session_id="s3"))
expect("a plan without one does not", "Keep-warm is on" in start and "hibernate" not in start)
limits(10)
set_state("s2", stopped=True)
set_state("s3", stopped=True)


def due(pct, reset_min, why=""):
    return K.hibernation_due(time.time() + reset_min * 60 + 60, why,
                             {"pct": pct, "reset_epoch": time.time() + reset_min * 60, "reset_min": reset_min})


expect("an /away to a near reset in a full window hibernates", due(90, 90))
expect("one to a reset hours off checkpoints and halts instead", not due(90, 180))
expect("saying hibernate still hibernates", due(50, 180, "hibernate until the reset"))

# The owner's own /core-dump in a turn halts the session too.
begin("r6")
hook("hook-prompt", session_id="r6", prompt="finish up, then /core-dump")
hook("hook-stop", session_id="r6", transcript_path=skill_transcript("r6", "core-dump", age_min=0))
expect("a dump in the owner's turn halts the session", state("r6")["stopped"] is True and state("r6")["dumped"] is True)

# A message that only stops the session parks it: no wake and no job report until the owner types.
begin("p1")
out = hook("hook-prompt", session_id="p1", prompt="pause for now, I'll tell you when to resume")
expect("a plain pause stops the wakes", state("p1")["stopped"] is True and "paused this session" in ctx(out))
out = hook("hook-prompt", session_id="p1", prompt="<task-notification>\n<summary>Background command \"build\" completed</summary>")
expect("a job report does not start a turn in a paused session", out.get("decision") == "block" and "paused by the owner" in out["reason"])
hook("hook-prompt", session_id="p1", prompt="ok resume")
expect("the owner's next message lifts the pause", state("p1")["stopped"] is False and not state("p1")["paused"])
for i, said in enumerate(("pause until I say so", "stop, till I'm back", "pause until further notice")):
    begin("p3-%d" % i)
    hook("hook-prompt", session_id="p3-%d" % i, prompt=said)
    expect("%r pauses" % said, state("p3-%d" % i)["paused"])
SWITCH_FILE = ENV["KEEPWARM_SWITCH"]
begin("p4")
os.rename(SWITCH_FILE, SWITCH_FILE + ".off")
hook("hook-prompt", session_id="p4", prompt="pause for now")
out = hook("hook-prompt", session_id="p4", prompt="<task-notification>\n<summary>Background command \"build\" completed</summary>")
os.rename(SWITCH_FILE + ".off", SWITCH_FILE)
expect("a pause holds with keep-warm switched off", out.get("decision") == "block")
for i, said in enumerate(("Please pause the fleet for now", "Stop, show me the docs and the tldr", "stop asking about ipc restarts",
                          "pause until the build finishes", "stop here until 5pm")):
    begin("p2-%d" % i)
    hook("hook-prompt", session_id="p2-%d" % i, prompt=said)
    expect("%r is an instruction, not a pause" % said, not state("p2-%d" % i)["paused"])

# Every wake reads the session's ledger of open work (open tasks, decision pages handed to the owner,
# running jobs, an owed ipc ask). While it is not empty, no wake text allows a bare "warm".
TASKS = ENV["KEEPWARM_TASK_STORE"]
os.environ["KEEPWARM_TASK_STORE"] = TASKS
task_file = os.path.join(TASKS, "1.json")
now_ts = time.time()
scenarios = {
    "none": None,
    "act": {"kind": "act", "text": "cut the release", "at": now_ts},
    "act-served": {"kind": "act", "text": "cut the release", "at": now_ts, "served": True},
    "hold": {"kind": "hold", "text": "hold, the schema is yours", "at": now_ts},
    "hold-challenged": {"kind": "hold", "text": "hold, the schema is yours", "at": now_ts, "challenged": True, "ticks": 1},
}
for with_task in (True, False):
    if with_task:
        json.dump({"id": "1", "subject": "Port the parser", "status": "pending"}, open(task_file, "w"))
    elif os.path.exists(task_file):
        os.unlink(task_file)
    for name, declared in scenarios.items():
        sid = "ledger-%s-%s" % (name, with_task)
        begin(sid)
        if declared:
            set_state(sid, declared=dict(declared))
        text = ctx(fire(sid))
        expect("%s with a task open: the wake names it" % name if with_task else "%s with nothing open: the wake says so" % name,
               ("Port the parser" in text) if with_task else ("Ledger of open work: empty" in text))
        expect("%s: a bare warm is %s" % (name, "never allowed with open work" if with_task else "allowed when the ledger is empty"),
               ("exactly one word" not in text and "bare \"warm\" is not an answer" in text) if with_task
               else ("exactly one word: warm" in text))
        set_state(sid, stopped=True)
if os.path.exists(task_file):
    os.unlink(task_file)

# The other ledger sources, each read by itself. A decision page counts only for the session that handed it over.
pages = os.path.join(T, "pages")
for slug, session, project in (("mine-page", "ledger-src", "/tmp/proj"),
                               ("mine-friendly", "csync-catch-4e", "~/tmp/elsewhere"),
                               ("sibling-page", "other-3c", "/tmp/proj"),
                               ("sibling-tilde", "other-3c", "~/tmp/proj"),
                               ("their-page", "other-3c", "/tmp/other")):
    os.makedirs(os.path.join(pages, slug))
    json.dump({"origin": {"session": session, "project": project}}, open(os.path.join(pages, slug, "config.json"), "w"))
dp_stub = os.path.join(T, "dp.sh")
open(dp_stub, "w").write("#!/bin/bash\nprintf 'mine-page\\nmine-friendly\\nsibling-page\\nsibling-tilde\\ntheir-page\\n'\n")
K.DP_SH, K.DP_REG = dp_stub, pages
K.ipc_owed = lambda sid: False   # never the owner's live broker
real_aliases = K.session_aliases
K.session_aliases = lambda sid: ["csync-catch-4e"]   # never the owner's live roster
items = K.ledger("ledger-src", {"cwd": "/tmp/proj", "bg_jobs": ["make build"]})
expect("a decision page stored under the session's UUID is on the ledger", any("mine-page" in i for i in items))
expect("a page stored under the session's friendly id is too, whatever its project", any("mine-friendly" in i for i in items))
expect("a sibling session's page in the same project is not, in either path spelling",
       not any("sibling-page" in i or "sibling-tilde" in i for i in items))
expect("another project's page is not", not any("their-page" in i for i in items))
expect("a running job is", "job running: make build" in items)
K.session_aliases = lambda sid: []
expect("with no friendly id to read, only the UUID's pages count",
       [i.split()[2] for i in K.ledger("ledger-src", {"cwd": "/tmp/proj"}) if "decision page" in i] == ["mine-page"])
fake_bin = os.path.join(T, "fakebin")
os.makedirs(fake_bin)
roster = {"peers": [{"sessionId": "u-1", "aliases": ["a-1", "a-2"]}, {"sessionId": "u-2", "aliases": ["b-1"]},
                    {"sessionId": "svc:x", "aliases": ["x"]}, "junk", {"aliases": None}]}
open(os.path.join(fake_bin, "claude-ipc"), "w").write("#!/bin/bash\ncat <<'EOF'\n%s\nEOF\n" % json.dumps(roster))
os.chmod(os.path.join(fake_bin, "claude-ipc"), 0o755)
real_path = os.environ["PATH"]
os.environ["PATH"] = fake_bin + os.pathsep + real_path
expect("the friendly ids come from this session's roster row alone", real_aliases("u-1") == ["a-1", "a-2"] and real_aliases("u-2") == ["b-1"])
expect("a session the roster does not know has none, and so does a malformed row", real_aliases("nope") == [] and real_aliases("") == [])
os.environ["PATH"] = real_path
os.environ["PATH"] = os.path.join(T, "empty-bin") + os.pathsep + "/usr/bin" + os.pathsep + "/bin"
expect("with no claude-ipc at all there are none", real_aliases("u-1") == [])
os.environ["PATH"] = real_path
K.DP_SH = ""
expect("an empty ledger is empty", K.ledger("ledger-src", {"cwd": "/tmp/proj"}) == [])
expect("a job the Stop input shows running is kept for the cron path, an endless one is not",
       K.running_jobs({"background_tasks": [{"status": "running", "command": "make build"},
                                            {"status": "running", "command": "npm run dev"},
                                            {"status": "completed", "command": "sleep 1"},
                                            {"status": "running", "description": "review seat"}]}) == ["make build", "review seat"])

# A project memory that forbids unasked dumps ends the dump order. Only the name and description count.
mem = os.path.join(T, "projects", "-tmp-proj", "memory")
os.makedirs(mem)
ENV["KEEPWARM_PROJECTS_DIR"] = os.path.join(T, "projects")
K.PROJECTS_DIR = ENV["KEEPWARM_PROJECTS_DIR"]
for text, hit in (("no-core-dumps-drive-through-compaction", True), ("never dump unasked, that wake included", True),
                  ("Don't core-dump on your own", True), ("do not dump the session", True),
                  ("Sessions always end in a core-dump; compaction is never a keep-warm step", False),
                  ("User relies on /catchup and /core-dump for long sessions", False),
                  ("feedback-no-premature-core-dumps", True), ("never write a core dump unasked", True),
                  ("Always core-dump at the end, never skip the core dump", False), ("never forget to run core-dump", False),
                  ("do not skip core-dump before ending", False), ("feedback_never-skip-core-dump", False),
                  ("no more than one core dump per day is fine", False), ("never run a heap dump in prod", False),
                  ("never heap dump the server", False)):
    expect("memory wording %r %s" % (text[:40], "forbids" if hit else "does not forbid"), bool(K.NO_DUMP_MEMORY.search(text)) is hit)


def declared_done_dump(sid, **kw):
    begin(sid)
    set_state(sid, declared={"kind": "hold", "done": True, "text": "nothing", "at": time.time()})
    return ctx(fire(sid, tokens=300000, cache=45, away=100, **kw))


expect("with no such memory a declared 'nothing' dumps on the first wake", "full /core-dump" in declared_done_dump("ban-0"))
open(os.path.join(mem, "feedback_other.md"), "w").write(
    "---\nname: feedback_other\ndescription: Sessions always end in a core-dump\n---\nnever dump? body text is not read\n")
expect("a memory that wants dumps does not stop one", "full /core-dump" in declared_done_dump("ban-1"))
open(os.path.join(mem, "feedback_dumps.md"), "w").write(
    "---\nname: feedback_dumps\ndescription: Never dump unasked, the last wake included\n---\n")
out = declared_done_dump("ban-2")
expect("a no-dump memory ends the order, so no wake reaches the session", "core-dump" not in out and out == "")
expect("and the session is finished", state("ban-2")["stopped"] is True)
expect("with an event naming the memory", any(e["ev"] == "dump-banned" and e["memory"] == "feedback_dumps.md" for e in events("ban-2")))
begin("ban-3")
hook("hook-stop", session_id="ban-3", transcript_path=quiet, cwd="/tmp/proj")
set_state("ban-3", hint={"done": True, "at": time.time()})
expect("an /away the owner gave is an ask, so it still checkpoints", "full /core-dump" in ctx(fire("ban-3", away=30, cache=10)))
os.unlink(os.path.join(mem, "feedback_dumps.md"))

# A chosen dump within an hour of the owner's last typed message is held as a warm tick.
text = declared_done_dump("recent-0", typed_ago=10)
expect("the owner wrote 10 minutes ago: no dump, a warm tick", "core-dump" not in text and "keeps the cache warm" in text)
expect("and the hold is logged", any(e["ev"] == "dump-held" for e in events("recent-0")))
# A closed usage gate means no more pings, so the owner-recent hold may not turn its dump into one.
gate_run(10, 95, int(time.time()) + 3600)
begin("recent-g")
out = fire("recent-g", away=30, cache=45, typed_ago=30)
expect("gate closed, the owner wrote 30 minutes ago: neither a ping nor a dump",
       ctx(out) == "" and not state("recent-g").get("dump_asked") and state("recent-g")["wakes"] == 0)
expect("and the log says it waited on the owner, not that it warmed",
       any(e["ev"] == "wait" and "owner wrote" in e["why"] for e in events("recent-g")) and not any(e["ev"] == "wake" for e in events("recent-g")))
begin("recent-g2")
expect("the same closed gate an hour and a half after they wrote writes the dump",
       "full /core-dump" in ctx(fire("recent-g2", away=100, cache=45, typed_ago=90)))
gate_run(10, 10, int(time.time()) + 3600)
expect("while the same order 90 minutes after they wrote goes through", "full /core-dump" in declared_done_dump("recent-1", typed_ago=90))
begin("recent-2")
set_state("recent-2", hint={"done": True, "at": time.time()})
expect("an /away is never held", "full /core-dump" in ctx(fire("recent-2", away=30, cache=10, typed_ago=2)))
limits(96)
begin("recent-3")
expect("nor is a window running out", "/core-dump mini" in ctx(fire("recent-3", away=30, cache=10, typed_ago=2)))
limits(10)
begin("typed-0")
expect("the owner's prompt records when they typed", time.time() - state("typed-0")["typed_at"] < 60)
long_ago = time.time() - 7200
set_state("typed-0", typed_at=long_ago)
hook("hook-prompt", session_id="typed-0", prompt="<task-notification>\n<summary>job done</summary>")
expect("a job report does not", state("typed-0")["typed_at"] == long_ago)

expect("bad hook input never blocks", subprocess.run([sys.executable, KW, "hook-prompt"], input="not json", capture_output=True, text=True, env=ENV).returncode == 0)
finish()

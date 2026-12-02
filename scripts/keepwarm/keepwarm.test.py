"""Drives keepwarm.py's hooks in one-shot mode, the revert path, in a temp folder.
The recurring job, which is the default, is in keepwarm-recurring.test.py.

Run: python3 ~/.claude/scripts/keepwarm/keepwarm.test.py
"""
import importlib.util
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
LIMITS = os.path.join(T, "limits.json")
ONESHOT = os.path.join(T, "oneshot")
open(ONESHOT, "w").close()
ENV = dict(os.environ, KEEPWARM_DIR=os.path.join(T, "kw"), KEEPWARM_SWITCH=SWITCH, KEEPWARM_ONESHOT_FILE=ONESHOT,
           CLAUDE_CODE_ENTRYPOINT="cli", KEEPWARM_NO_STATUSLINE="1",
           USAGE5H_LIMITS=LIMITS, USAGE5H_DIR=os.path.join(T, "u5"),
           USAGE5H_CLAUDE_JSON=os.path.join(T, "claude.json"), KEEPWARM_TASK_STORE=os.path.join(T, "tasks"),
           USAGE_GATE_FILE=os.path.join(T, "gate-open.json"), USAGE_GATE_PCT="90",
           KEEPWARM_WATCH_5H="on", KEEPWARM_WATCH_7D="on")
os.makedirs(ENV["KEEPWARM_TASK_STORE"])
# Without its own gate file the suite read the machine's real usage, so a real weekly
# window past 90% closed the gate and turned every due wake below into a dump.
with open(ENV["USAGE_GATE_FILE"], "w") as f:
    json.dump({"5h": {"pct": 10}, "week": {"pct": 10}}, f)


def tasks(*statuses):
    for p in os.listdir(ENV["KEEPWARM_TASK_STORE"]):
        os.remove(os.path.join(ENV["KEEPWARM_TASK_STORE"], p))
    for i, s in enumerate(statuses):
        with open(os.path.join(ENV["KEEPWARM_TASK_STORE"], "%d.json" % i), "w") as f:
            json.dump({"id": str(i), "status": s}, f)


def signed_in(org):
    with open(ENV["USAGE5H_CLAUDE_JSON"], "w") as f:
        json.dump({"oauthAccount": {"organizationUuid": org}}, f)


signed_in("org-a")


def limits(pct):
    with open(LIMITS, "w") as f:
        json.dump({"5h": {"pct": pct}, "resets_at": str(int(time.time() + 7200))}, f)


limits(10)


def transcript(tokens):
    p = os.path.join(T, "t-%d.jsonl" % tokens)
    with open(p, "w") as f:
        f.write(json.dumps({"type": "assistant", "message": {"usage": {
            "input_tokens": 0, "cache_read_input_tokens": tokens, "cache_creation_input_tokens": 0}}}) + "\n")
    return p


def hook(cmd, **inp):
    r = subprocess.run([sys.executable, KW, cmd], input=json.dumps(inp), capture_output=True, text=True, env=ENV)
    return json.loads(r.stdout) if r.stdout.strip() else {}


def age(sid, minutes):
    p = os.path.join(T, "kw", sid + ".json")
    st = json.load(open(p))
    st["last_activity"] = time.time() - minutes * 60
    json.dump(st, open(p, "w"))


def wake(sid, tokens, idle):
    age(sid, idle)
    return hook("hook-prompt", session_id=sid, prompt="[keepwarm] idle check",
                transcript_path=transcript(tokens), cwd="/tmp/proj")


def ctx(out):
    return (out.get("hookSpecificOutput") or {}).get("additionalContext", "")


def state1(sid):
    return json.load(open(os.path.join(T, "kw", sid + ".json")))


def wake_turn_ends(sid, dumped):
    p = os.path.join(T, "%s-wake-%d.jsonl" % (sid, time.time() * 1000))
    block = {"type": "tool_use", "name": "Skill", "input": {"skill": "core-dump"}} if dumped else {"type": "text", "text": "busy"}
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    open(p, "w").write(json.dumps({"type": "assistant", "timestamp": stamp, "message": {"content": [block]}}) + "\n")
    hook("hook-stop", session_id=sid, transcript_path=p)


# Off: no arming, every wake skipped.
expect("off: session start asks nothing", hook("hook-start", session_id="s0") == {})
hook("hook-prompt", session_id="s0", prompt="hello")
expect("off: a wake is blocked", wake("s0", 300000, 50).get("decision") == "block")

open(SWITCH, "w").close()
out = hook("hook-start", session_id="s1")
expect("on: session start asks for one one-shot cron", "CronCreate" in ctx(out) and "recurring false" in ctx(out)
       and "delete any job" in ctx(out))
env_p = dict(ENV, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
r = subprocess.run([sys.executable, KW, "hook-start"], input='{"session_id":"h"}', capture_output=True, text=True, env=env_p)
expect("a headless session is never armed", r.stdout.strip() == "")

# The re-arm comes after the answer, never before it.
expect("the start asks to answer first, then re-arm", "Answer the owner's next message first" in ctx(out))

# Opened, asked, interrupted before any answer (session 90d2e6ca): no paid
# wakes and no core-dump of an empty session.
hook("hook-start", session_id="s11")
hook("hook-prompt", session_id="s11", prompt="a question interrupted before the answer")
expect("a session with no finished turn skips its wake", wake("s11", 300000, 56).get("decision") == "block")
expect("and stays stopped", wake("s11", 300000, 56).get("decision") == "block")
hook("hook-start", session_id="s12")
hook("hook-prompt", session_id="s12", prompt="a real question")
hook("hook-stop", session_id="s12")
expect("once a turn finished, the wake runs", "decision" not in wake("s12", 300000, 56))

# Small session (60k of 200k = 30%): warm, warm, full dump, stop.
hook("hook-prompt", session_id="s1", prompt="real work")
hook("hook-stop", session_id="s1")
early = wake("s1", 300000, 40)
expect("a wake 40 min after activity is not due and never blocked", "decision" not in early)
expect("it only re-arms and says the one word", "not due" in ctx(early) and "recurring false" in ctx(early)
       and "one word: warm" in ctx(early))
w1 = wake("s1", 300000, 56)
expect("small: wake 1 at 56 min only keeps warm", "keeps the cache warm" in ctx(w1))
expect("a due wake also arms the next one", "Re-arm keep-warm" in ctx(w1))
expect("small: wake 2 keeps warm", "keeps the cache warm" in ctx(wake("s1", 300000, 56)))
last = wake("s1", 300000, 56)
expect("small: wake 3 is the last and writes the full core-dump",
       "the last" in ctx(last) and "full /core-dump" in ctx(last) and "not mini" in ctx(last))
expect("the last wake does not arm another", "Re-arm keep-warm" not in ctx(last))
expect("after the last wake, wakes are skipped", wake("s1", 300000, 56).get("decision") == "block")
hook("hook-prompt", session_id="s1", prompt="I'm back")
expect("the owner returning resets keep-warm", "keeps the cache warm" in ctx(wake("s1", 300000, 56)))

# Large session (150k = 75%): warm once, then the full dump, then stop.
hook("hook-prompt", session_id="s2", prompt="x")
expect("large: wake 1 keeps warm", "keeps the cache warm" in ctx(wake("s2", 750000, 56)))
expect("large: wake 2 is the full dump", "full /core-dump" in ctx(wake("s2", 750000, 56)))
expect("large: then stops", wake("s2", 750000, 56).get("decision") == "block")

# The wake's own turn ending must not reset the idle clock (the double-wake bug).
hook("hook-prompt", session_id="s5", prompt="x")
wake("s5", 300000, 56)
p5 = os.path.join(T, "kw", "s5.json")
at_wake = json.load(open(p5))["last_activity"]
time.sleep(1.1)
hook("hook-stop", session_id="s5")
st5 = json.load(open(p5))
expect("a wake turn's Stop leaves the clock at the wake", st5["last_activity"] == at_wake
       and "in_wake" not in st5)
hook("hook-stop", session_id="s5")
expect("an ordinary turn's Stop still moves the clock", json.load(open(p5))["last_activity"] > at_wake)
st5 = json.load(open(p5))
st5["last_activity"] -= 56 * 60
json.dump(st5, open(p5, "w"))
nxt = hook("hook-prompt", session_id="s5", prompt="[keepwarm] idle check", transcript_path=transcript(300000))
expect("so the next wake 56 min later is due, not a re-arm", "keeps the cache warm" in ctx(nxt))

# Health check: after a wake's turn, did the ping actually find the cache warm?
EVENTS = os.path.join(T, "kw", "events.jsonl")


def usage_transcript(name, read, create):
    p = os.path.join(T, "u-%s.jsonl" % name)
    with open(p, "w") as f:
        f.write(json.dumps({"type": "assistant", "message": {"usage": {
            "input_tokens": 1, "cache_read_input_tokens": read, "cache_creation_input_tokens": create}}}) + "\n")
    return p


def health(sid):
    rows = [json.loads(line) for line in open(EVENTS)] if os.path.exists(EVENTS) else []
    return [r for r in rows if r["sid"] == sid and r["ev"] == "ping-health"]


def wake_then_stop(sid, tp):
    hook("hook-prompt", session_id=sid, prompt="x")
    wake(sid, 300000, 56)
    hook("hook-stop", session_id=sid, transcript_path=tp)
    return health(sid)


h = wake_then_stop("h1", usage_transcript("warm", 300000, 5000))
expect("health: a read-heavy wake turn is judged warm", len(h) == 1 and h[0]["verdict"] == "warm"
       and h[0]["cache_read"] == 300000 and h[0]["cache_creation"] == 5000)
h = wake_then_stop("h2", usage_transcript("cold", 0, 200000))
expect("health: a cold rebuild (no read) is judged cold", len(h) == 1 and h[0]["verdict"] == "cold")
h = wake_then_stop("h3", usage_transcript("rewrite", 100000, 10000))
expect("health: a write at 10% of the read is cold (the bar is under 10%)", h[0]["verdict"] == "cold")
h = wake_then_stop("h4", usage_transcript("edge", 100000, 9999))
expect("health: a write just under 10% of the read is warm", h[0]["verdict"] == "warm")
h = wake_then_stop("h5", os.path.join(T, "no-such-transcript.jsonl"))
expect("health: no usage to read is logged unknown, never guessed", len(h) == 1 and h[0]["verdict"] == "unknown")
hook("hook-prompt", session_id="h6", prompt="x")
hook("hook-stop", session_id="h6", transcript_path=usage_transcript("warm", 300000, 5000))
expect("health: an ordinary turn's Stop logs no verdict", health("h6") == [])

# The Stop hook moves the clock: a turn that just ended makes the next wake early.
hook("hook-prompt", session_id="s4", prompt="x")
age("s4", 50)
hook("hook-stop", session_id="s4")
out = hook("hook-prompt", session_id="s4", prompt="[keepwarm] idle check", transcript_path=transcript(300000))
expect("a turn that just ended defers the wake by re-arming, not blocking", "decision" not in out and "not due" in ctx(out))

# A broken one-shot chain is re-linked on the owner's next prompt, once.
hook("hook-start", session_id="s6")
expect("an owner prompt while a wake is pending adds nothing",
       ctx(hook("hook-prompt", session_id="s6", prompt="work")) == "")
p6 = os.path.join(T, "kw", "s6.json")
st6 = json.load(open(p6))
st6["armed_at"] = time.time() - 3600
json.dump(st6, open(p6, "w"))
relink = ctx(hook("hook-prompt", session_id="s6", prompt="back after the wake never fired"))
expect("a missed wake is re-armed on the owner's next prompt",
       "no wake is pending" in relink and "CronCreate" in relink and "delete any job" in relink)
expect("and only once", ctx(hook("hook-prompt", session_id="s6", prompt="next")) == "")
hook("hook-prompt", session_id="s7", prompt="x")
wake("s7", 750000, 56)
wake("s7", 750000, 56)
st7 = json.load(open(os.path.join(T, "kw", "s7.json")))
st7["armed_at"] = time.time() - 3600
json.dump(st7, open(os.path.join(T, "kw", "s7.json"), "w"))
expect("a finished cycle re-arms when the owner returns",
       "no wake is pending" in ctx(hook("hook-prompt", session_id="s7", prompt="back")))

# An owner-run /core-dump ends keep-warm for this absence (enh-scrape kept waking at 76%).
hook("hook-prompt", session_id="s8", prompt="x")
expect("an owner /core-dump adds no re-arm", ctx(hook("hook-prompt", session_id="s8", prompt="/core-dump")) == "")
expect("a wake after an owner dump is skipped with no turn", wake("s8", 760000, 56).get("decision") == "block")
expect("even a not-due wake after a dump is skipped", wake("s8", 760000, 20).get("decision") == "block")
hook("hook-prompt", session_id="s8", prompt="back again")
expect("the owner's next prompt resumes keep-warm", "keeps the cache warm" in ctx(wake("s8", 760000, 56)))
hook("hook-prompt", session_id="s9", prompt="fix the core-dump skill, then /catchup later")
expect("prose about core-dump does not stop keep-warm", "keeps the cache warm" in ctx(wake("s9", 300000, 56)))

# A /clear arms nothing; a wake armed before it is skipped; the next prompt re-links.
expect("a cleared session start asks for no cron", hook("hook-start", session_id="s10", source="clear") == {})
expect("a pre-clear wake is skipped with no turn", wake("s10", 90000, 56).get("decision") == "block")
expect("the owner's first prompt after the clear re-links",
       "no wake is pending" in ctx(hook("hook-prompt", session_id="s10", prompt="/catchup")))
expect("a startup session start still arms", "CronCreate" in ctx(hook("hook-start", session_id="s11", source="startup")))

# Prompts the owner did not type are not the owner coming back (clanky-opus, 2026-10-21).
hook("hook-prompt", session_id="s12", prompt="x")
st12 = json.load(open(os.path.join(T, "kw", "s12.json")))
st12["armed_at"] = time.time() - 3600
st12["wakes"] = 1
json.dump(st12, open(os.path.join(T, "kw", "s12.json"), "w"))
for p in ("Your claude.ai usage limit has reset. Continue the task you were working on.",
          "<task-notification> done </task-notification>", "Another Claude session sent a message: hi",
          "[usage-carry] reply with one word: warm"):
    expect("not the owner, no re-arm: " + p[:24], ctx(hook("hook-prompt", session_id="s12", prompt=p)) == "")
expect("and the wake count survives them", json.load(open(os.path.join(T, "kw", "s12.json")))["wakes"] == 1)
expect("the owner's own prompt still re-links", "no wake is pending" in ctx(hook("hook-prompt", session_id="s12", prompt="back")))

# clanky-fable on 2026-12-01: background jobs reported in every few minutes all night,
# each report's turn restarted the away clock, and four wakes priced the owner as
# 52 minutes gone when they had been gone 5 hours or more.
def st_of(sid):
    return json.load(open(os.path.join(T, "kw", sid + ".json")))


def set_work_at(sid, ago_min):
    st = st_of(sid)
    st["work_at"] = time.time() - ago_min * 60
    json.dump(st, open(os.path.join(T, "kw", sid + ".json"), "w"))


hook("hook-prompt", session_id="s13", prompt="x")
hook("hook-stop", session_id="s13")
set_work_at("s13", 300)
hook("hook-prompt", session_id="s13", prompt="<task-notification> done </task-notification>")
hook("hook-stop", session_id="s13")
expect("a background job's turn does not restart the away clock", time.time() - st_of("s13")["work_at"] > 290 * 60)
expect("but it does move the cache clock", time.time() - st_of("s13")["last_activity"] < 60)
hook("hook-prompt", session_id="s13", prompt="Stop hook feedback: fix the format")
hook("hook-stop", session_id="s13")
expect("nor does a Stop hook's continuation of that turn", time.time() - st_of("s13")["work_at"] > 290 * 60)
hook("hook-prompt", session_id="s13", prompt="back now")
hook("hook-stop", session_id="s13")
expect("the owner's own turn does", time.time() - st_of("s13")["work_at"] < 60)

# The vg session on 2026-11-01: told to re-arm at its resume, it never did, and no
# wake ever came again. The turn's end now checks.
RESUME = "[usage-resume] The 5h window has reset. Continue the work you parked."
hook("hook-prompt", session_id="s30", prompt="x")
hook("hook-prompt", session_id="s30", prompt=RESUME)
no_cron = transcript(300000)
with open(no_cron, "a") as f:
    f.write(json.dumps({"type": "user", "message": {"content": RESUME}}) + "\n")
stop = hook("hook-stop", session_id="s30", transcript_path=no_cron)
expect("a resume that never re-armed is sent back to do it", stop.get("decision") == "block" and "CronCreate" in stop.get("reason", ""))
expect("and only once", hook("hook-stop", session_id="s30", transcript_path=no_cron).get("decision") is None)
hook("hook-prompt", session_id="s31", prompt="x")
hook("hook-prompt", session_id="s31", prompt=RESUME)
with_cron = os.path.join(T, "t-cron.jsonl")
with open(with_cron, "w") as f:
    f.write(json.dumps({"type": "user", "message": {"content": RESUME}}) + "\n")
    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "CronCreate", "input": {
        "cron": "1 2 3 4 *", "prompt": "[keepwarm] idle check"}}]}}, separators=(",", ":")) + "\n")
expect("a resume that re-armed is left alone", hook("hook-stop", session_id="s31", transcript_path=with_cron).get("decision") is None)
hook("hook-prompt", session_id="s32", prompt="x")
expect("an ordinary turn is never sent back", hook("hook-stop", session_id="s32", transcript_path=no_cron).get("decision") is None)

# The usage window closing in: leave a dump while a turn still works.
hook("hook-prompt", session_id="s33", prompt="x")
limits(96)
text = ctx(wake("s33", 300000, 56))
expect("above 95%% a wake writes the mini dump", "/core-dump mini" in text and "96%" in text)
expect("the mini dump says how to build the full one", "Build the full dump" in text and "dump again" in text)
expect("it is asked, not finished, until the wake turn really ran it", state1("s33").get("dump_asked") and not state1("s33").get("stopped"))
wake_turn_ends("s33", dumped=True)
expect("and keep-warm is finished", state1("s33")["stopped"] is True)
expect("so the next wake never runs", wake("s33", 300000, 56).get("decision") == "block")

hook("hook-prompt", session_id="s34", prompt="x")
limits(90)
text = ctx(wake("s34", 300000, 56))
expect("a window that will not last through the warm-ups gets a full dump", "full /core-dump" in text and "/core-dump mini" not in text)

spec = importlib.util.spec_from_file_location("keepwarm_mod", KW)
K = importlib.util.module_from_spec(spec)
spec.loader.exec_module(K)


def verdict(pct, reset_min, chains=1):
    return K.window_dump({"pct": pct, "reset_min": reset_min, "spent_pct": 98}, chains)


expect("a window about to reset is just waited out", verdict(90, 10) is None)
expect("a comfortable window is left alone", verdict(40, 120) is None)
expect("an early window's fast pace is not an alarm", verdict(60, 200) is None)
expect("a mostly-gone window burning fast gets a dump", verdict(90, 120) == "dump")
expect("pings alone can sink it when many sessions share the window", verdict(84, 280, 5) == "dump")
expect("one session's pings do not", verdict(84, 280, 1) is None)
expect("the mini line beats everything", verdict(95, 5) == "mini")
expect("no reading is never treated as danger", K.window_dump(None, 1) is None)
expect("an unknown reset time is never treated as danger", K.window_dump({"pct": 90, "reset_min": None, "spent_pct": 98}, 1) is None)

hook("hook-prompt", session_id="s36", prompt="x")
limits(96)
text = ctx(wake("s36", 300000, 5))
expect("nothing is dumped out from under someone just here", "core-dump" not in text)
expect("a tight window brings the next wake closer", "CronCreate" in text)
at = json.load(open(os.path.join(T, "kw", "s36.json")))["armed_at"]
expect("at most 25 minutes away", at - time.time() <= 25 * 60 + 5)

hook("hook-prompt", session_id="s37", prompt="x")
limits(99)
text = ctx(wake("s37", 300000, 56))
expect("99% still tries the mini dump rather than giving up", "/core-dump mini" in text)
hook("hook-prompt", session_id="s38", prompt="x")
limits(99)
expect("99% with the owner just here is skipped", wake("s38", 300000, 5).get("decision") == "block")

hook("hook-prompt", session_id="s39", prompt="x")
limits(10)
gate_env = dict(ENV)
ENV["USAGE_GATE_FILE"] = os.path.join(T, "gate.json")
ENV["USAGE_GATE_PCT"] = "90"
with open(ENV["USAGE_GATE_FILE"], "w") as f:
    json.dump({"5h": {"pct": 10}, "week": {"pct": 95}}, f)
text = ctx(wake("s39", 300000, 56))
expect("a usage gate leaves a dump instead of going quiet without one", "full /core-dump" in text)
# A gate closed on 5h alone does not outvote a fresh low 5h reading (dumps at 2% used, 2026-11-30).
hook("hook-prompt", session_id="s39b", prompt="x")
with open(ENV["USAGE_GATE_FILE"], "w") as f:
    json.dump({"5h": {"pct": 95}, "week": {"pct": 10}}, f)
text = ctx(wake("s39b", 300000, 56))
expect("a gate closed on 5h against a fresh 10% reading does not dump", "/core-dump" not in text)
ENV.update(gate_env)

# A closed usage gate follows the recurring job's rules: the dump waits for the due fire, a
# busy session is not dumped, the owner's per-window switches count, the dump is confirmed
# by the wake turn really running /core-dump, and an existing dump ends it.
shut_env = dict(ENV)
ENV["USAGE_GATE_FILE"] = os.path.join(T, "gate-shut.json")
with open(ENV["USAGE_GATE_FILE"], "w") as f:
    json.dump({"5h": {"pct": 10}, "week": {"pct": 95}}, f)


hook("hook-prompt", session_id="g1", prompt="x")
text = ctx(wake("g1", 300000, 20))
expect("a closed gate does not dump before the wake is due", "/core-dump" not in text and "not due" in text)
expect("and nothing is marked asked or stopped", not state1("g1").get("dump_asked") and not state1("g1").get("stopped"))
text = ctx(wake("g1", 300000, 56))
expect("it dumps at the due fire", "full /core-dump" in text)
expect("asked, not yet finished, and the chain re-armed", state1("g1").get("dump_asked") and not state1("g1").get("stopped")
       and "CronCreate" in text)
wake_turn_ends("g1", dumped=False)
expect("a wake turn that declined the dump leaves the session live", not state1("g1").get("stopped")
       and not state1("g1").get("dumped") and state1("g1").get("declines") == 1)
wake("g1", 300000, 56)
wake_turn_ends("g1", dumped=True)
expect("a wake turn that really ran /core-dump finishes it", state1("g1")["stopped"] is True and state1("g1")["dumped"] is True)

hook("hook-prompt", session_id="g2", prompt="x")
st = state1("g2")
st["dumped"] = True
json.dump(st, open(os.path.join(T, "kw", "g2.json"), "w"))
expect("a closed gate with a dump already written goes quiet", wake("g2", 300000, 56).get("decision") == "block")
expect("and stops", state1("g2")["stopped"] is True)

hook("hook-prompt", session_id="g3", prompt="x")
ENV["KEEPWARM_WATCH_7D"] = "off"
expect("a weekly gate the owner switched off does not dump", "/core-dump" not in ctx(wake("g3", 300000, 56)))
ENV["KEEPWARM_WATCH_7D"] = "on"

fake_bin = os.path.join(T, "bin")
os.makedirs(fake_bin, exist_ok=True)
with open(os.path.join(fake_bin, "claude-ipc"), "w") as f:
    f.write("#!/bin/sh\necho 'owed: 1 ask from peer'\n")
os.chmod(os.path.join(fake_bin, "claude-ipc"), 0o755)
hook("hook-prompt", session_id="g4", prompt="x")
ENV["PATH"] = fake_bin + os.pathsep + shut_env["PATH"]
text = ctx(wake("g4", 300000, 56))
ENV["PATH"] = shut_env["PATH"]
expect("a session still owing an ipc answer is not dumped by the gate", "/core-dump" not in text)
ENV.clear()
ENV.update(shut_env)
ENV.update(gate_env)

# A spent 5h window: the wake would be refused, so it is skipped before the model runs.
hook("hook-prompt", session_id="s13", prompt="x")
limits(100)
expect("a wake into a spent window is skipped", wake("s13", 300000, 56).get("decision") == "block")
expect("even a not-due one", wake("s13", 300000, 10).get("decision") == "block")
limits(10)
expect("an open window wakes as before", "keeps the cache warm" in ctx(wake("s13", 300000, 56)))

# A hibernating session keeps itself warm; keep-warm must not ping it a second time.
hook("hook-prompt", session_id="s14", prompt="x")
os.makedirs(os.path.join(T, "u5"), exist_ok=True)
json.dump({"hibernate": {"strategy": "resume", "at": time.time(), "reset_epoch": time.time() + 7200}},
          open(os.path.join(T, "u5", "s14.json"), "w"))
expect("a wake while hibernating is skipped", wake("s14", 300000, 56).get("decision") == "block")
expect("not a re-arm either", wake("s14", 300000, 10).get("decision") == "block")
expect("a hibernation wake prompt is not the owner",
       ctx(hook("hook-prompt", session_id="s14", prompt="[usage-resume] The 5h window has reset.")) == "")

# The owner switched accounts while away: the cache went with the old one, so a
# wake would only pay the new account to rebuild it (2026-10-22).
hook("hook-start", session_id="s15")
hook("hook-prompt", session_id="s15", prompt="a real question")
hook("hook-stop", session_id="s15")
expect("same account: the wake runs", "decision" not in wake("s15", 300000, 56))
hook("hook-prompt", session_id="s16", prompt="a real question")
hook("hook-stop", session_id="s16")
signed_in("org-b")
expect("switched account: the wake is skipped", wake("s16", 300000, 56).get("decision") == "block")
expect("and the chain stays stopped", wake("s16", 300000, 56).get("decision") == "block")
hook("hook-prompt", session_id="s16", prompt="back on the new account")
hook("hook-stop", session_id="s16")
expect("an owner turn on the new account re-baselines it", "decision" not in wake("s16", 300000, 56))
signed_in("org-a")

# A session whose task list is all done is not thereby finished: the owner may be
# mid-conversation, so its first wake is a warm tick (2026-11-30, a dump after 52 idle
# minutes in a live exchange). Only the agent's own "If no reply: nothing" makes it a dump.
for sid, sts, want in (("s17", ("completed", "completed"), "warm"), ("s18", ("completed", "in_progress"), "warm"),
                       ("s19", ("pending",), "warm"), ("s20", (), "warm")):
    tasks(*sts)
    hook("hook-prompt", session_id=sid, prompt="a real question")
    hook("hook-stop", session_id=sid)
    c = ctx(wake(sid, 60000, 56))
    got = "dump" if "/core-dump" in c else "warm"
    expect("tasks %s, no declaration: first wake is %s" % (",".join(sts) or "none", want), got == want)
tasks("completed", "completed")
hook("hook-prompt", session_id="s17d", prompt="a real question")
hook("hook-stop", session_id="s17d", last_assistant_message="All shipped.\nIf no reply: nothing, it is all done")
expect("tasks done and the agent declared nothing is left: first wake is the dump",
       "/core-dump" in ctx(wake("s17d", 60000, 56)))
expect("and the done session's chain stops", wake("s17d", 60000, 56).get("decision") == "block")
hook("hook-prompt", session_id="s17h", prompt="a real question")
hook("hook-stop", session_id="s17h", last_assistant_message="Which one?\nIf no reply: hold, your pick")
expect("a declared hold is not a declaration of done", "/core-dump" not in ctx(wake("s17h", 60000, 56)))
tasks()

# Claude Code clears a list once every task is done, so an empty store in a session
# that made tasks means finished, not "no list" (seen live 2026-10-22). That still does
# not dump by itself.
made = os.path.join(T, "t-made.jsonl")
with open(made, "w") as f:
    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "TaskCreate"}],
                        "usage": {"input_tokens": 0, "cache_read_input_tokens": 60000}}}, separators=(",", ":")) + "\n")
hook("hook-prompt", session_id="s21", prompt="a real question")
hook("hook-stop", session_id="s21", transcript_path=made)
age("s21", 56)
c = ctx(hook("hook-prompt", session_id="s21", prompt="[keepwarm] idle check", transcript_path=made, cwd="/tmp/proj"))
expect("a session whose finished list was cleared still warms on its first wake", "/core-dump" not in c)
hook("hook-prompt", session_id="s21d", prompt="a real question")
hook("hook-stop", session_id="s21d", transcript_path=made, last_assistant_message="Done.\nIf no reply: nothing")
age("s21d", 56)
c = ctx(hook("hook-prompt", session_id="s21d", prompt="[keepwarm] idle check", transcript_path=made, cwd="/tmp/proj"))
expect("and dumps on its first wake once the agent declared nothing is left", "/core-dump" in c)
hook("hook-prompt", session_id="s22", prompt="a real question")
hook("hook-stop", session_id="s22", transcript_path=transcript(60000))
expect("a session that never made tasks keeps the usual plan", "/core-dump" not in ctx(wake("s22", 60000, 56)))

# A broken input never blocks the owner.
r = subprocess.run([sys.executable, KW, "hook-prompt"], input="not json", capture_output=True, text=True, env=ENV)
expect("bad hook input never blocks", r.returncode == 0 and "block" not in r.stdout)
finish()

#!/usr/bin/env python3
"""Does every knob about AI models change what an agent gets?

Each knob in the Limits and Models groups is set two ways in a throwaway home, and the script
that should obey it is run both times with the same made-up readings. The answers must differ.
A knob with no row here fails, so a new one cannot be added without being connected.

  knobs.test.py            every knob, one line each
  knobs.test.py PATTERN    only the keys that contain PATTERN

NOT_YET lists what is known to be broken. Such a row does not fail the run, and it does once
the knob starts working, so the list cannot go stale.
Nothing here reads the owner's settings or readings, and nothing calls a model.
"""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

REAL = os.path.expanduser("~/.claude")
SCRIPTS = os.path.join(REAL, "scripts")
# Groups whose knobs are about models, and the one key in them that is not.
GROUPS, OTHER = ("Limits", "Models"), {"svc.brew_idle_hours"}

NOT_YET = {
    ("ops.weekpace", "pacer"): "replaced by the schedule",
    ("ops.weekpace_aim_pct", "pacer"): "replaced by the schedule",
    ("ops.weekpace_ramp_pct", "pacer"): "replaced by the schedule",
    ("ops.weekpace_daily_pct", "pacer"): "replaced by the schedule",
    ("ops.weekpace_day_aim_pct", "pacer"): "replaced by the schedule",
    ("ops.weekpace_blocks", "pacer"): "replaced by the schedule",
    ("ops.weekpace_from_hour", "pacer"): "replaced by the schedule",
    ("ops.weekpace_to_hour", "pacer"): "replaced by the schedule",
}


class Home:
    """A home folder with the real scripts, and its own settings, readings and logs."""

    def __init__(self, policy, week=50, five=None, codex=50):
        self.root = tempfile.mkdtemp(prefix="knobs-")
        self.sid = str(uuid.uuid4())
        c = os.path.join(self.root, ".claude")
        for d in ("policy", "widgets", "logs", "keepwarm", "codex"):
            os.makedirs(os.path.join(c, d))
        for d in ("scripts", "hinters", "adapters"):
            os.symlink(os.path.join(REAL, d), os.path.join(c, d))
        shutil.copy(os.path.join(REAL, "policy/registry.json"), os.path.join(c, "policy"))
        self.write("policy/policy.json", {"global": {k: v if isinstance(v, dict) and "until" in v else {"value": v} for k, v in policy.items()}, "projects": {}})
        self.write("settings.json", {})
        now = int(time.time()) + 1800   # half past, so "3d 23h" does not turn over between two runs
        limits = {"week": {"pct": week}, "resets_at_weekly": now + 4 * 86400}
        if five is not None:
            limits.update({"5h": {"pct": five}, "resets_at": now + 3 * 3600})
        self.write("widgets/.limits.json", limits)
        self.write("codex/limits.json", {"rateLimits": {"primary": {"usedPercent": codex, "windowDurationMins": 10080, "resetsAt": now + 4 * 86400}}})
        open(os.path.join(c, ".keepwarm-on"), "w").close()
        self.c = c
        keep = ("PATH", "TMPDIR", "LANG", "USER", "SHELL")
        self.env = dict({k: os.environ[k] for k in keep if k in os.environ}, HOME=self.root,
                        POLICY_CODEX=os.path.join(c, "codex/limits.json"), CODEX_GATE_CACHE=os.path.join(c, "codex/limits.json"),
                        CODEX_GCC_ROOT=os.path.join(REAL, "adapters/codex"),
                        COMPACT_GATE_DIR=os.path.join(c, "through"), KEEPWARM_WAKE_DIR=self.root, USAGE5H_WAKES=self.root)

    def write(self, name, data):
        with open(os.path.join(self.root, ".claude", name), "w") as f:
            json.dump(data, f)

    def run(self, *argv, stdin=None, **env):
        """What a script says, on both streams, without the ids and paths that change every run."""
        r = subprocess.run(argv, input=json.dumps(stdin) if stdin is not None else "", capture_output=True, text=True, timeout=60,
                           env=dict(self.env, **env), cwd=self.root)
        text = r.stdout + r.stderr + "exit %d" % r.returncode
        return text.replace(self.sid, "SID").replace(self.sid[:8], "SID").replace(self.root, "HOME")

    def python(self, folder, code):
        return self.run(sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (os.path.join(SCRIPTS, folder), code))

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)
        try:
            os.remove("/tmp/claude-weeklyhint-" + self.sid[:8])
        except OSError:
            pass


# ── Who listens: each takes a Home and gives what an agent would get ──

def warning(h):
    return h.run("bash", os.path.join(REAL, "hinters/25-weekly-usage.sh"), stdin={"session_id": h.sid, "prompt": "x"}, CLAUDE_HINT_SID=h.sid)


def steps(h):
    return h.run(sys.executable, SCRIPTS + "/usage/usage5h.py", "hook-post", stdin={"session_id": h.sid, "tool_name": "Read", "tool_input": {}})


def session_start(h):
    return h.run("bash", SCRIPTS + "/pol/pol.sh", "inject", stdin={"session_id": h.sid, "cwd": h.root})


def seat_plan(h):
    return h.run(sys.executable, SCRIPTS + "/pol/seat-mix.py", "6", "--unclear", "2", "--judgment", "1")


def fable_seat(h):
    return h.run("bash", SCRIPTS + "/hooks/guard-model-tier.sh",
                 stdin={"session_id": h.sid, "tool_name": "Agent", "tool_input": {"model": "fable", "prompt": "review this"}})


def codex_seat(h):
    return h.run("bash", REAL + "/adapters/codex/bin/codex-gcc", "gate")


def codex_start(h):
    """The hook every dispatched Codex session starts with. A cap of zero stops the allowed one right after the check."""
    root = os.path.join(h.c, "codex-root")
    os.makedirs(os.path.join(root, "state"))
    for d in ("bin", "hooks"):
        os.symlink(os.path.join(REAL, "adapters/codex", d), os.path.join(root, d))
    return h.run("bash", REAL + "/adapters/codex/hooks/session-start.sh", stdin={"session_id": h.sid, "cwd": h.root},
                 GCC_DISPATCH="1", CODEX_SEAT_CAP="0", CODEX_GCC_ROOT=root)


def astra(h):
    return h.run("bash", SCRIPTS + "/policy.sh", "astra")


def general(h):
    return h.run("bash", SCRIPTS + "/policy.sh", "general")


def codex_note(h):
    return h.run("bash", SCRIPTS + "/policy.sh", "codex")


def review_lane(h):
    """What the review lane says about Codex, with an answer from before the switch turned still cached."""
    cache = os.path.join(h.root, "probe.json")
    with open(cache, "w") as f:
        json.dump({n: {"ok": True, "detail": "cached", "at": time.time()} for n in ("codex", "gemini-4-hydrogen")}, f)
    return h.python("review-lane", "import importlib.util as u\n"
                    "s = u.spec_from_file_location('rl', %r); m = u.module_from_spec(s); s.loader.exec_module(m)\n"
                    "m.CACHE = %r\nprint(m.codex_gated(), m.probes(False)['codex']['detail'])" % (SCRIPTS + "/review-lane/review-lane.py", cache))


def early_dump(h):
    """Keep-warm's checkpoint ahead of a 5-hour window that will not last."""
    return h.python("keepwarm", "import keepwarm as k; print(k.window_dump(k.window_reading(), 55))")


def review(h):
    return h.python("review-lane", "import importlib.util as u\n"
                    "s = u.spec_from_file_location('rl', %r); m = u.module_from_spec(s); s.loader.exec_module(m)\n"
                    "print(m.codex_lane('normal'), m.codex_lane('smart'))" % (SCRIPTS + "/review-lane/review-lane.py"))


def heavy(h):
    return h.run("bash", SCRIPTS + "/hooks/guard-policy.sh", stdin={"session_id": h.sid, "tool_name": "Bash", "cwd": h.root,
                                                                 "tool_input": {"command": "lm imagine \"a cat\""}})


def background(h):
    return h.run("bash", SCRIPTS + "/cron/usage-gate.sh")


def warm_gate(h):
    return h.python("keepwarm", "import keepwarm; print(keepwarm.usage_gated('x', None))")


def warm_plan(h):
    return h.python("keepwarm", "import keepwarm as k\nk.apply_knobs()\nout = []\n"
                    "for ctx in (120000, 300000, 550000, 790000, 830000):\n for hour in (0.5, 1.5, 3, 5.5, 6.5, 8, 14, 21):\n  for away in (53, 56, 120, 240, 480, 900):\n   for wakes in (0, 1, 3):\n"
                    "    out.append(k.next_step(ctx, None, None, 98, False, wakes, away, 54, hour, None, 0, None, False, due_min=k.IDLE_DUE_MIN)[0])\n"
                    "print(out)")


def leaving(h):
    return h.python("keepwarm", "import keepwarm as k; print(k.owner_setting('away.finish', None, '', 'finish'))")


def held_wake(h):
    return h.python("keepwarm", "import keepwarm as k; print(k.halt_wakes_policy({}))")


def compaction(h, hour="15", done=2, turns=4):
    """An opted-in session that has already compacted and been spoken to this many times today."""
    os.makedirs(h.env["COMPACT_GATE_DIR"], exist_ok=True)
    marker = os.path.join(h.env["COMPACT_GATE_DIR"], h.sid)
    open(marker, "w").close()
    os.utime(marker, (time.time() - 3600,) * 2)
    os.makedirs(os.path.join(h.c, "compact-gate"), exist_ok=True)
    with open(os.path.join(h.c, "compact-gate/events.jsonl"), "w") as f:
        f.write(json.dumps({"sid": h.sid, "ev": "on"}) + "\n" + (json.dumps({"sid": h.sid, "ev": "allowed", "day": "1"}) + "\n") * done)
    transcript = os.path.join(h.root, "t.jsonl")
    with open(transcript, "w") as f:
        f.write((json.dumps({"type": "user", "origin": {"kind": "human"}, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())}) + "\n") * turns)
    return h.run("bash", SCRIPTS + "/session-mgmt/compact-gate.sh", "hook", COMPACT_GATE_HOUR=hour,
                 stdin={"trigger": "auto", "session_id": h.sid, "transcript_path": transcript})


def spend(h):
    return h.run(sys.executable, SCRIPTS + "/hooks/guard-seat-spend.py", SEAT_SPEND_DIR=os.path.join(h.c, "spend"),
                 stdin={"hook_event_name": "PreToolUse", "session_id": h.sid, "cwd": h.root, "tool_name": "Agent",
                        "tool_input": {"model": "opus", "effort": "high", "prompt": "x", "description": "x"}})


def spend_midway(h):
    """The same, in a session that was already told about $30."""
    os.makedirs(os.path.join(h.c, "spend"), exist_ok=True)
    with open(os.path.join(h.c, "spend", ".seat-spend-%s.json" % h.sid), "w") as f:
        json.dump({"reached": {h.root: 30}, "dispatches": [{"ts": time.time(), "kind": "agent", "model": "opus", "effort": "high", "est": 30, "desc": "y"}]}, f)
    return spend(h)


def after_reset(h):
    return h.run(sys.executable, SCRIPTS + "/usage/usage5h.py", "hook-prompt",
                 stdin={"session_id": h.sid, "prompt": "Your usage limit has reset. Continue.", "transcript_path": ""})


def schedule(mode, aim=60):
    """A saved Pace schedule, as the app writes one."""
    return {"version": 1, "revision": 1, "active": "s", "schedules": {"s": {
        "name": "s", "zone": "UTC", "mode": mode, "stop": True, "aim_range": [1, 100], "rules": [],
        "base": {"aim": {"shape": "fixed", "value": aim}, "slowdown": {"width": 5, "power": 1}}}}}


PACE = {"ops.weekpace_schedule": schedule("always")}
SLOW, HOT = {"week": 59}, {"week": 85}

# key: rows of (who listens, probe, one value, another value, readings, other settings)
def hour_from_now(n):
    return (time.localtime().tm_hour + n) % 24


ROWS = {
    "ops.usage_watch_7d": [("weekly warning", warning, "on", "off", HOT, {}), ("pacer", steps, "on", "off", SLOW, PACE),
                           ("keep-warm", warm_gate, "on", "off", {"week": 95}, {})],
    "ops.usage_watch_5h": [("5-hour warning", warning, "on", "off", {"five": 85}, {}), ("5-hour steps", steps, "on", "off", {"five": 92}, {}),
                           ("early checkpoint", early_dump, "on", "off", {"five": 93}, {}),
                           ("keep-warm", warm_gate, "on", "off", {"five": 95}, {})],
    "ops.usage_gate_pct": [("background jobs", background, 80, 95, HOT, {}), ("keep-warm", warm_gate, 80, 95, HOT, {})],
    "ops.usage7d_warn_pct": [("weekly warning", warning, 75, 88, HOT, {}), ("budget note", general, 75, 88, HOT, {})],
    "ops.usage7d_danger_pct": [("weekly warning", warning, 82, 95, HOT, {}), ("budget note", general, 82, 95, HOT, {})],
    "ops.codex_warn_pct": [("budget note", codex_note, 60, 88, {"codex": 78}, {})],
    "ops.usage5h_amber_pct": [("5-hour steps", steps, 75, 88, {"five": 82}, {}), ("5-hour warning", warning, 75, 88, {"five": 82}, {})],
    "ops.usage5h_red_pct": [("5-hour steps", steps, 85, 95, {"five": 91}, {}), ("5-hour warning", warning, 85, 95, {"five": 91}, {})],
    "ops.usage5h_brake_pct": [("5-hour steps", steps, 92, 99, {"five": 94}, {})],
    "ops.usage5h_reset_resume": [("after a reset", after_reset, "always", "never", {}, {})],
    "ops.weekpace_schedule": [("pacer", steps, schedule("always"), schedule("off"), SLOW, {})],
    "ops.weekpace": [("pacer", steps, "always", "off", SLOW, PACE)],
    "ops.weekpace_aim_pct": [("pacer", steps, 60, 90, SLOW, dict(PACE, **{"ops.weekpace": "always"}))],
    "ops.weekpace_ramp_pct": [("pacer", steps, 2, 20, SLOW, dict(PACE, **{"ops.weekpace": "always"}))],
    "ops.weekpace_daily_pct": [("pacer", steps, 5, 30, SLOW, dict(PACE, **{"ops.weekpace": "always"}))],
    "ops.weekpace_day_aim_pct": [("pacer", steps, 30, 90, SLOW, dict(PACE, **{"ops.weekpace": "always"}))],
    "ops.weekpace_blocks": [("pacer", steps, "0-0:30", "0-0:90", SLOW, dict(PACE, **{"ops.weekpace": "always"}))],
    "compact_gate.night_from_hour": [("compaction at night", lambda h: compaction(h, "21", 5), 20, 23, {}, {})],
    "compact_gate.night_to_hour": [("compaction at night", lambda h: compaction(h, "10", 5), 11, 8, {}, {})],
    # hours around the present one, with room for the clock to move on during the run
    "ops.weekpace_from_hour": [("pacer", steps, hour_from_now(-1), hour_from_now(2), SLOW,
                                dict(PACE, **{"ops.weekpace": "overnight", "ops.weekpace_to_hour": hour_from_now(3)}))],
    "ops.weekpace_to_hour": [("pacer", steps, hour_from_now(3), hour_from_now(0), SLOW,
                              dict(PACE, **{"ops.weekpace": "overnight", "ops.weekpace_from_hour": hour_from_now(-1)}))],
    "compact_gate.day_max_compactions": [("compaction", compaction, 1, 9, {}, {})],
    "compact_gate.day_max_turns": [("compaction", compaction, 2, 50, {}, {})],
    "ops.subagent_model": [("session start", session_start, "opus", "haiku", {}, {}), ("seat planner", seat_plan, "opus", "haiku", {}, {})],
    "ops.workflow_size": [("session start", session_start, "medium", "large", {}, {}), ("seat planner", seat_plan, "small", "large", {}, {})],
    "ops.seat_effort": [("session start", session_start, "lean", "thorough", {}, {}), ("seat planner", seat_plan, "lean", "thorough", {}, {})],
    "model.fable": [("sub-agent gate", fable_seat, "allow", "block", {}, {})],
    "ops.fable_warn_pct": [("sub-agent gate", fable_seat, 60, 88, HOT, {})],
    "ops.fable_strong_pct": [("sub-agent gate", fable_seat, 82, 95, HOT, {})],
    "model.codex": [("codex start", codex_start, "allow", "block", {}, {}), ("review lane", review_lane, "allow", "block", {}, {}),
                    ("session start", session_start, "allow", "encourage", {}, {})],
    "ops.codex_gate_pct": [("codex gate", codex_seat, 60, 95, {"codex": 80}, {})],
    "ops.astra_warn_pct": [("review note", astra, 60, 88, {"codex": 78}, {})],
    "ops.astra_strong_pct": [("review note", astra, 82, 95, {"codex": 85}, {})],
    "review.quick_model": [("review picker", review, "sol", "luna", {}, {})],
    "review.quick_effort": [("review picker", review, "low", "high", {}, {"review.quick_model": "astra"})],
    "review.premium_model": [("review picker", review, "sol", "astra", {}, {})],
    "review.premium_effort": [("review picker", review, "medium", "max", {}, {})],
    "model.heavy_local": [("permission hook", heavy, "allow", "warn", {}, {})],
    "seats.spend_ask_usd": [("spend gate", spend, 5, 100, {}, {}), ("spend gate, midway", spend_midway, 5, 100, {}, {})],
    "seats.spend_gate": [("spend gate", spend, "nudge", "off", {}, {"seats.spend_ask_usd": 5})],
    "keepwarm.friction_m": [("keep-warm", warm_plan, 0, 30, {}, {})],
    "keepwarm.due_min": [("keep-warm", warm_plan, 30, 58, {}, {})],
    "keepwarm.max_pings": [("keep-warm", warm_plan, 1, 12, {}, {})],
    "keepwarm.compact_margin_pct": [("keep-warm", warm_plan, 0, 40, {}, {})],
    "keepwarm.band_from_hour": [("keep-warm", warm_plan, 2, 13, {}, {"keepwarm.band_to_hour": 18, "keepwarm.band_weight_pct": 0})],
    "keepwarm.band_to_hour": [("keep-warm", warm_plan, 4, 18, {}, {"keepwarm.band_from_hour": 2, "keepwarm.band_weight_pct": 0})],
    "keepwarm.band_weight_pct": [("keep-warm", warm_plan, 0, 300, {}, {"keepwarm.band_from_hour": 2, "keepwarm.band_to_hour": 18})],
    "keepwarm.band_ease_h": [("keep-warm", warm_plan, 0, 6, {}, {"keepwarm.band_from_hour": 2, "keepwarm.band_to_hour": 5, "keepwarm.band_weight_pct": 0})],
    "away.finish": [("keep-warm", leaving, "finish", "stop", {}, {})],
    "away.halt_wakes": [("keep-warm", held_wake, "hold", "allow", {}, {})],
}


def ask(probe, key, value, readings, others):
    h = Home(dict(others, **{key: value}), **readings)
    try:
        return probe(h)
    finally:
        h.close()


def judge(row):
    """(key, who, verdict, detail) for one listener of one knob."""
    key, (who, probe, a, b, readings, others) = row
    try:
        one, again, two = (ask(probe, key, v, readings, others) for v in (a, a, b))
    except Exception as e:  # noqa: BLE001 - a probe that breaks is a failed row, not the end of the run
        return key, who, "FAIL", "the probe broke: %r" % e
    if one != again:
        return key, who, "FAIL", "the same setting gave two answers:\n%s\n%s" % (one[:300], again[:300])
    known = NOT_YET.get((key, who))
    if one != two:
        return (key, who, "FAIL", "works now; take it off NOT_YET") if known else (key, who, "ok", "")
    return (key, who, "not yet", known) if known else (key, who, "FAIL", "both settings gave: %s" % one[:300])


def pause(row):
    """A pause on Watch the week, for one listener: off while it lasts, and back by itself on time."""
    key, (who, probe, on, off, readings, others) = row
    end = int(time.time()) + 6
    during, after = ask(probe, key, off, readings, others), ask(probe, key, on, readings, others)
    h = Home(dict(others, **{key: {"value": off, "until": end, "then": on}}), **readings)
    try:
        first = probe(h)
        late = time.time() >= end
        time.sleep(max(0, end - time.time()) + 1.1)
        second = probe(h)
    except Exception as e:  # noqa: BLE001
        return key, who, "FAIL", "the probe broke: %r" % e
    finally:
        h.close()
    if late:
        return key, who, "FAIL", "too slow to see the pause; run it again"
    said = [] if first == during else ["it was not off during the pause"]
    said += [] if second == after else ["it was not back when the pause ended"]
    return key, who, "FAIL" if said else "ok", " and ".join(said) or "pause"


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    with open(os.path.join(REAL, "policy/registry.json")) as f:
        keys = [r["key"] for r in json.load(f) if r.get("group") in GROUPS and r["key"] not in OTHER]
    rows = [(k, r) for k in ROWS for r in ROWS[k] if only in k]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        out = list(pool.map(judge, rows)) + list(pool.map(pause, [r for r in rows if r[0] == "ops.usage_watch_7d"]))
    out += [(k, "nobody", "FAIL", "no row here says what it changes") for k in keys if k not in ROWS and only in k]
    out += [(k, "nobody", "FAIL", "a row for a knob the registry does not have") for k in ROWS if k not in keys and only in k]
    for key, who, verdict, detail in out:
        print("%-8s %-34s %-20s %s" % (verdict, key, who, detail))
    count = {v: sum(o[2] == v for o in out) for v in ("ok", "not yet", "FAIL")}
    print("\n%d work, %d not connected yet, %d failed" % (count["ok"], count["not yet"], count["FAIL"]))
    return 1 if count["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())

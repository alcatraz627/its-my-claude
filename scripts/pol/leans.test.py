#!/usr/bin/env python3
"""Checks the owner's leans: what agents hear, when they hear it, and who may change the list.

Runs the real command on a scratch list, never the owner's. Usage: python3 leans.test.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import leans
import when

HERE = os.path.dirname(os.path.abspath(__file__))
LEANS = os.environ.get("LEANS", os.path.join(HERE, "leans.py"))
T = tempfile.mkdtemp(prefix="leans-test-")
LIMITS = os.path.join(T, "limits.json")
CODEX = os.path.join(T, "codex.json")
fails = []


def ok(name, cond, detail=""):
    print("%s  %s%s" % ("pass" if cond else "FAIL", name, "" if cond else "  " + repr(detail)[:400]))
    if not cond:
        fails.append(name)


def run(*argv, stdin="", real=False, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("POL_ROOT", "LEANS_STATE")}
    e.update(POLICY_LIMITS=LIMITS, POLICY_CODEX=CODEX, LEANS_STATE=os.path.join(T, "heard"))
    if not real:
        e["POL_ROOT"] = os.path.join(T, "policy")
    e.update(env)
    r = subprocess.run([sys.executable, LEANS, *argv], input=stdin, capture_output=True, text=True, env=e)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def week(pct, codex=10):
    with open(LIMITS, "w") as f:
        json.dump({"week": {"pct": pct}, "5h": {"pct": 5}, "resets_at": int(time.time()) + 9000}, f)
    with open(CODEX, "w") as f:
        json.dump({"rateLimits": {"secondary": {"usedPercent": codex}}}, f)


def start(sid):
    out = run("hook-start", stdin=json.dumps({"session_id": sid}))[1]
    return json.loads(out)["additionalContext"] if out else ""


def prompt(sid, **env):
    return run("hook-prompt", stdin="hello", CLAUDE_HINT_SID=sid, **env)[1]


week(50)
ok("with no leans, a session hears nothing at its start or after", (start("a"), prompt("a")) == ("", ""), start("a"))

run("add", "Handing over work", "less", "Do the main work yourself.")
run("add", "Gemini Neon", "usual", "Try it.")
said = start("a")
ok("a lean is heard in the owner's own words", 'Less: Handing over work ("Do the main work yourself.").' in said, said)
ok("a row set to usual is left out", "Neon" not in said, said)
ok("agents are told to decide, and that it is not a target", "decide yourself" in said and "not a target" in said, said)
ok("a session that has heard it is not told again", prompt("a") == "", prompt("a"))
first = prompt("b")
ok("a session already running when the first lean was written hears it on its next message", "Less: Handing over work" in first and "(changed)" not in first, first)

run("set", "gemini-neon", "--way", "more")
again = prompt("a")
ok("a change is heard once by a running session, and says it changed", "(changed)" in again and "More: Gemini Neon" in again and prompt("a") == "", again)
ok("after a compaction the session hears the list again", "More: Gemini Neon" in start("a"), "")

run("add", "Fable", "less", "Say what it buys.", "--while", "week:80")
ok("a lean tied to a meter is quiet below its number", "Fable" not in run("say")[1], run("say"))
week(80)
ok("and at the number itself", "Fable" not in run("say")[1], run("say"))
week(81)
crossed = prompt("a")
ok("crossing the number is heard as a change", "Fable (while the weekly meter is above 80%" in crossed, crossed)
os.utime(LIMITS, (time.time() - 4000, time.time() - 4000))
ok("an old reading does not count as above it", "Fable" not in run("say")[1], run("say"))
ok("a meter that goes quiet is not announced as a change", prompt("a") == "", prompt("a"))
week(50, codex=91)
week(85)
run("add", "Opus", "ask", "--while", "week:80")
said = start("ask")
ok("a lean to be asked about is heard as that, and says how to ask", "Ask first: Opus" in said and "in one line" in said, said)
week(50, codex=91)
ok("under its level it is not heard, nor how to ask", "Ask first" not in start("ask"), start("ask"))
run("remove", "opus")
run("add", "Astra", "less", "--while", "codex:90")
ok("the Codex meter works the same way", "Astra (while the Codex weekly meter is above 90%)" in run("say")[1], run("say"))

run("set", "handing-over-work", "--for", "2h")
ok("a lean for a while applies until its time", "Handing over work" in run("say")[1], run("say"))
later = str(int(time.time()) + 3 * 3600)
ok("and stops by itself after it", "Handing over work" not in run("say", POL_NOW=later)[1], run("say", POL_NOW=later))

for i in ("handing-over-work", "gemini-neon", "fable", "astra"):
    run("remove", i)
gone = prompt("a")
ok("removing the last lean tells a session that heard them, once", "no longer apply" in gone and prompt("a") == "", gone)
ok("a session that never heard one is told nothing", prompt("c") == "", prompt("c"))

ok("a second lean about the same thing is refused", run("add", "Sol", "more")[0] == 0 and run("add", "sol", "less")[0] == 2)
for name, argv in {"an unknown direction": ("add", "X", "lots"), "a meter with no number": ("add", "X", "less", "--while", "week"),
                   "two conditions at once": ("add", "X", "less", "--while", "week:80", "--for", "2h"),
                   "a row that is not there": ("set", "nope", "--way", "less"), "a very long sentence": ("add", "X", "less", "w" * 300)}.items():
    code, _, err = run(*argv)
    ok("%s is refused and says why" % name, code == 2 and err.startswith("leans: "), (code, err))
ok("refusals changed nothing", [r["id"] for r in json.loads(run("json")[1])["leans"]] == ["sol"], run("json"))

store = os.path.join(T, "policy", "leans.json")
run("set", "sol", "--words", 'Line one\n"quoted" \\n and {"json": 1}')
heard = run("say")[1]
ok("quotes, line breaks and slashes stay one plain line", "\n" not in heard and "\\" not in heard and '"quoted"' in heard, heard)
with open(store, "w") as f:
    f.write("{half a file")
ok("a broken list says nothing and breaks nothing", run("hook-prompt", stdin="x", CLAUDE_HINT_SID="d")[:2] == (0, ""), run("say"))
ok("and is not overwritten by a change", run("add", "Y", "more")[0] == 2 and open(store).read() == "{half a file", open(store).read())

real = os.path.expanduser("~/.claude/policy/leans.json")
before = os.path.exists(real) and open(real).read()
code, _, err = run("add", "From an agent", "more", real=True, CLAUDECODE="1")
ok("an agent cannot change the owner's own list", code == 2 and "owner" in err and before == (os.path.exists(real) and open(real).read()), (code, err))


def when_cases():
    at = 1_800_000_000
    meter = {"meter": {"id": "codex.week", "gt": 70}}
    duration = 604800

    def reading(pct=72, seen=at, reset=at + duration // 2, window="fixture-window"):
        return {"shape": 1, "state": "good", "value": pct, "at": seen, "good_until": seen + 120,
                "resets_at": reset, "more": {"window_id": window}}

    def rule(name, value="more", **extra):
        return dict(id=name, value=value, **extra)

    def score(rules, facts=None, now=at, **extra):
        row = dict(id="fixture", target="appetite.fixture", base="usual", rules=rules, **extra)
        return when.evaluate_row(row, {"codex.week": reading()} if facts is None else facts, now)

    group = {"all": [meter, {"any": [{"until": at - 1}, {"from": at}]}]}
    first = rule("first", when=group)
    second = rule("second", value="less")
    fail_group = {"all": [meter, {"until": at - 1}]}
    ok("nested all and any use first match and give a percentage",
       score([first, second])["rule"] == "first" and "Codex week at 72%" in score([first, second])["reason"])
    ok("reorder changes the winner", score([second, first])["rule"] == "second")
    ok("false dominates unknown inside all", when.match_when(fail_group, {}, at).applies is False)
    ok("true dominates unknown inside any", when.match_when({"any": [meter, {"from": at}]}, {}, at).applies is True)
    work, home = {"id": "org-work", "name": "work@example.com"}, {"id": "org-home", "name": "home@example.com"}
    on_work = {"account": {"is": "org-work", "name": "Work"}}
    held = lambda seen, cond=on_work: when.match_when(cond, {when.ACCOUNT: seen}, at)
    ok("a rule can follow the signed-in account, and says which", held(work).applies is True and held(work).reason == "Signed in as Work"
       and held(home).applies is False)
    ok("or every account but one", held(home, {"account": {"not": "org-work"}}).applies is True
       and held(work, {"account": {"not": "org-work"}}).applies is False)
    ok("an account that cannot be read is unknown, never a match either way", held(None).applies is None
       and held(None, {"account": {"not": "org-work"}}).applies is None)
    for bad in ({}, {"is": "a", "not": "b"}, {"is": "a b"}, {"is": 4}, {"is": "a", "mail": "x"}):
        try:
            when.validate_condition({"account": bad})
            ok("a malformed account is refused", False, bad)
        except when.Invalid:
            pass
    ok("off and ended rules yield to the next row",
       score([{**first, "enabled": False}, second])["rule"] ==
       score([{**first, "end": {"until": at}}, second])["rule"] == "second")
    ok("rule snooze yields to the next rule and wakes at the exact time",
       score([{**first, "snooze": {"until": at + 15}}, second])["rule"] == "second" and
       score([{**first, "snooze": {"until": at}}, second])["rule"] == "first")
    ok("row snooze yields to plain and wakes at the exact time",
       score([first], snooze={"until": at + 15})["value"] == "usual" and
       score([first], snooze={"until": at})["rule"] == "first")
    ok("missing and old readings differ",
       score([first], facts={})["uncertain"] and not score([first], facts={})["stale"] and
       score([first], now=at + 120)["stale"])
    row = {"id": "fixture", "target": "appetite.fixture", "base": "usual", "rules": [rule("hot", when=meter)]}
    facts = {"codex.week": reading()}
    known = when.evaluate_row(row, facts, at)
    held = when.evaluate_row(row, facts, at + 121, known)
    still_held = when.evaluate_row(row, facts, at + 1800, held)
    ok("advice ages out once without sliding the deadline",
       held["value"] == still_held["value"] == "more" and held["retain_until"] == still_held["retain_until"] == at + 1920
       and when.evaluate_row(row, facts, at + 1920, still_held)["value"] == "usual")
    near_reset = {"codex.week": reading(reset=at + 60)}
    known = when.evaluate_row(row, near_reset, at)
    ok("a missed reset supplies neither the last usage nor a new window",
       when.evaluate_row(row, near_reset, at + 60, known)["value"] == "usual" and
       when.match_reset({"id": "codex.week"}, near_reset["codex.week"], at + 60).applies is None)

    reset = at + 1000
    original = {"codex.week": reading(reset=reset)}
    timer = when.arm({"reset": {"id": "codex.week", "offset_s": -200}}, original, at)
    earlier = {"codex.week": reading(reset=reset - 200)}
    later = {"codex.week": reading(reset=reset + 200)}
    switched = {"codex.week": reading(reset=reset + duration, window="next")}
    ok("a confirmed correction moves the reset in both directions",
       when.deadline(timer, earlier, at) == reset - 400 and when.deadline(timer, later, at) == reset)
    doc = {"rows": [{**row, "rules": [rule("hot", end=timer)]}]}
    ok("sleep across a bound reset records an end and preserves the rule",
       when.update_timers(doc, {}, reset + 1) and doc["rows"][0]["rules"][0]["enabled"] is False and
       doc["rows"][0]["rules"][0]["ended_at"] == reset - 200 and
       doc["rows"][0]["rules"][0]["value"] == "more")
    ok("an ended reset can be rearmed against the next observed reset",
       when.arm(timer, switched, at, timer["anchor"])["anchor"]["deadline"] == reset + duration - 200)
    ok("a different window cannot extend an old timer", when.deadline(timer, switched, at) == reset - 200)
    clock_before = {"reset": {"id": "codex.week", "edge": "end", "offset_s": -30, "test": "before"}}
    reading_near_end = {"codex.week": reading(reset=at + 60)}
    ok("Pace's reset cutoff is elapsed time", when.match_when(clock_before, reading_near_end, at + 29).applies is True
       and when.match_when(clock_before, reading_near_end, at + 30).applies is False)

    utc = when.instant
    spring = when.match_schedule({"zone": "America/New_York", "hours": ["02:30", "04:00"]}, utc("2026-03-08T07:10:00Z"))
    fall = when.match_schedule({"zone": "America/New_York", "hours": ["00:30", "02:30"]}, utc("2026-11-01T06:15:00Z"))
    ok("Pace's DST gap and repeat resolve to real instants",
       spring.applies and spring.start == utc("2026-03-08T07:00:00Z") and
       fall.applies and fall.end - fall.start == 3 * 3600)
    overnight = {"zone": "UTC", "weekdays": ["mon"], "hours": ["22:00", "08:00"]}
    ok("a wrapping Tuesday-morning span belongs to Monday",
       when.match_schedule(overnight, utc("2026-12-15T07:59:00Z")).applies and
       not when.match_schedule(overnight, utc("2026-12-15T08:00:00Z")).applies)

    # "claude usage > 80% and codex usage < 75% and claude reset > 2d12h away but not on friday", and a second rule for Friday
    reset_at, zone = utc("2026-12-21T14:30:00Z"), "Asia/Kolkata"
    friday = {"target": "appetite.astra", "base": "usual", "rules": [
        rule("room", "more", when={"all": [{"meter": {"id": "claude.week", "gt": 80}}, {"meter": {"id": "codex.week", "lt": 75}},
                                           {"reset": {"id": "claude.week", "edge": "end", "offset_s": -216000, "test": "before"}},
                                           {"schedule": {"zone": zone, "weekdays": ["mon", "tue", "wed", "thu", "sat", "sun"], "all_day": True}}]}),
        rule("friday", "less", when={"schedule": {"zone": zone, "weekdays": ["fri"], "all_day": True}})]}

    def composed(claude, codex, stamp):
        seen = {"claude.week": reading(pct=claude, seen=stamp - 1, reset=reset_at), "codex.week": reading(pct=codex, seen=stamp - 1, reset=reset_at + 86400)}
        return when.evaluate_row(friday, {k: {**v, "good_until": stamp + 60} for k, v in seen.items()}, stamp)
    thursday = utc("2026-12-17T06:30:00Z")
    ok("four joined parts hold on Thursday and say why",
       composed(81, 74, thursday)["value"] == "more" and
       composed(81, 74, thursday)["reason"] == "Claude week at 81%, Codex week at 74%, more than 2d 12h before Claude week resets, Thu")
    ok("each limit is exact, Friday is the second rule's, and 2d 12h to the second ends it",
       [composed(*x)["value"] for x in ((80, 74, thursday), (81, 75, thursday), (81, 74, thursday + 86400),
                                        (81, 74, reset_at - 216001), (81, 74, reset_at - 216000))]
       == ["usual", "usual", "less", "more", "usual"])

    import re
    ending = {"target": "appetite.x", "base": "usual", "rules": [rule("a", "more", end={"until": at + 180})]}
    ok("a choice with only an end says when it ends, as a day and a clock",
       re.fullmatch(r"Until (\w{3}|\d+ \w{3} \d{4}) \d\d:\d\d", when.evaluate_row(ending, {}, at)["reason"]))

    fixture = Path(T) / "when-home"
    root = fixture / ".claude/policy"
    root.mkdir(parents=True)
    registry_file = Path(HERE).parents[1] / "policy/registry.json"
    (root / "registry.json").write_bytes(registry_file.read_bytes())
    original_policy = (b'{"global":{"github.comment":{"value":"allow"},'
                       b'"slack.post":{"value":"block"},"git.commit":{"value":"block"}},"projects":{}}\n')
    (root / "policy.json").write_bytes(original_policy)
    (root / "leans.json").write_text('{"leans":[]}')
    fact_root = fixture / ".claude/facts"
    (fact_root / "now").mkdir(parents=True)
    (fact_root / "now/codex.week.json").write_text(json.dumps(reading()))
    env = {k: v for k, v in os.environ.items() if k not in when.AGENT}
    env.update(HOME=str(fixture), POL_ROOT=str(root), FACTS_ROOT=str(fact_root),
               GCC_WHEN="1", POL_NOW=str(at), FACTS_NOW=str(at), LEANS_STATE=str(fixture / "heard"))

    def cli(*args, tick=at, **extra):
        return subprocess.run([sys.executable, os.path.join(HERE, "when.py"), *args], text=True, capture_output=True,
                              env={**env, "POL_NOW": str(tick), **extra})

    def get(key, tick=at, **extra):
        return subprocess.run(["bash", os.path.join(HERE, "pol.sh"), "get", key], text=True, capture_output=True,
                              env={**env, "POL_NOW": str(tick), **extra}).stdout.strip()

    ok("the owner-only CLI guard refuses actual writes and permits list and dry run",
       cli("add", '{"id":"blocked","target":"github.comment"}', CODEX_THREAD_ID="fixture").returncode == 4
       and cli("list", CODEX_THREAD_ID="fixture").returncode == 0
       and cli("--dry-run", "add", '{"id":"blocked","target":"github.comment"}',
               CODEX_THREAD_ID="fixture").returncode == 0 and not (root / "when.json").exists())
    cli("add", '{"id":"comment","target":"github.comment"}').check_returncode()
    cli("add", json.dumps(rule("closed", "block", when=meter, end={"until": at + 180})),
        "--row", "comment").check_returncode()
    ok("the policy CLI uses the finished answer only with the switch on",
       get("github.comment") == "block" and get("github.comment", GCC_WHEN="0") == "allow")
    cli("add", '{"id":"push","target":"git.push_main"}').check_returncode()
    cli("add", json.dumps(rule("permit", "allow")), "--row", "push").check_returncode()
    ok("a stale or future permission answer cannot loosen the plain value",
       get("git.push_main") == "allow" and get("git.push_main", at + 60) == "ask"
       and get("git.push_main", at - 1) == "ask")
    (root / "when.answers.json").write_text('{"version":1,"targets":[]}')  # incomplete prior publication
    ok("a damaged answer also cannot loosen the plain value", get("git.push_main") == "ask")
    cli("refresh", "--force").check_returncode()
    old_bytes = (root / "when.answers.json").read_bytes()
    try:
        with patch.object(when.os, "replace", side_effect=OSError("simulated interruption")):
            when.atomic(root / "when.answers.json", {"example": "new"})
    except OSError:
        pass
    ok("interruption before atomic publication leaves the last finished bytes intact",
       (root / "when.answers.json").read_bytes() == old_bytes)
    ok("the reader sees a passed fixed expiry before the minute tick", get("github.comment", at + 180) == "allow")
    cli("refresh", "--force", tick=at + 180).check_returncode()
    ended = when.document(root)["rows"][0]["rules"][0]
    ok("the tick persists Off and a clock rewind cannot restart it",
       ended.get("enabled") is False and ended.get("ended_at") == at + 180 and get("github.comment") == "allow")
    ok("an ended fixed rule with its old date cannot be restarted",
       cli("on", "comment", "--rule", "closed", tick=at + 190).returncode == 2)
    cli("change", "comment", json.dumps({"end": {"until": at + 999}}), "--rule", "closed", tick=at + 190).check_returncode()
    cli("on", "comment", "--rule", "closed", tick=at + 190).check_returncode()
    ok("an owner can reuse the ended rule with its new end", when.document(root)["rows"][0]["rules"][0]["enabled"])
    at_end = at + 999
    counter = str(when.document(root)["revision"])
    commands = [
        ["refresh", "--force"],
        ["--revision", counter, "change", "comment", '{"end":{"until":1800001400},"enabled":true}',
         "--rule", "closed"],
    ]
    writers = [subprocess.Popen([sys.executable, os.path.join(HERE, "when.py"), *args],
                                env={**env, "POL_NOW": str(at_end)}, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE) for args in commands]
    for writer in writers:
        writer.communicate()
    edited = when.document(root)["rows"][0]["rules"][0]
    ok("an explicit owner edit wins a race with automatic expiry",
       all(w.returncode == 0 for w in writers) and edited["enabled"] and edited["end"]["until"] == at + 1400)

    revision = str(when.document(root)["revision"])
    common = [sys.executable, os.path.join(HERE, "when.py"), "--revision", revision, "change", "comment"]
    writers = [subprocess.Popen([*common, json.dumps({"base": option})], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE) for option in ("allow", "block")]
    for writer in writers:
        writer.communicate()
    ok("two revision-checked writers cannot overwrite one another",
       sorted(writer.returncode for writer in writers) == [0, 3])
    preview = cli("--json", "--dry-run", "migrate")
    ok("migration previews the converted rules and creates no backup", preview.returncode == 0
       and json.loads(preview.stdout)["legacy"][0]["target"] == "github.comment" and not (root / "when.json.bak").exists())
    cli("migrate").check_returncode()
    adopted = {row["target"]: row["id"] for row in when.document(root)["rows"]}
    ok("migration adopts compatible policy entries without replacing an existing row",
       adopted["github.comment"] == "comment" and adopted["slack.post"].startswith("policy.")
       and adopted["git.commit"].startswith("policy."))
    cli("change", adopted["slack.post"], '{"base":"allow"}').check_returncode()
    cli("rollback").check_returncode()
    rolled_back = {row["target"]: row for row in when.document(root)["rows"]}
    ok("migration retained the old bytes and rollback returned to the existing rules",
       (root / "policy.json").read_bytes() == original_policy and (root / "when.json.bak").exists()
       and "legacy" not in when.document(root) and "git.commit" not in rolled_back
       and rolled_back["slack.post"]["base"] == "allow")

    cli("add", '{"id":"astra","target":"appetite.astra","about":"Astra","base":"usual"}').check_returncode()
    cli("add", json.dumps(rule("room", when=meter)), "--row", "astra").check_returncode()
    text = subprocess.run([sys.executable, LEANS, "say"], env=env, capture_output=True, text=True).stdout
    ok("the real Appetite reader speaks a reason on its existing line", "Astra (Codex week at 72%)" in text
       and len(text.splitlines()) == 1)
    injected = subprocess.run(["bash", os.path.join(HERE, "pol.sh"), "inject"], input='{"cwd":"/fixture"}',
                              env=env, capture_output=True, text=True)
    ok("policy's existing SessionStart line receives the effective reason",
       "git.push_main=allow (Always)" in json.loads(injected.stdout)["additionalContext"])

    # Walk the original lean predicate against the rules produced by the importer.
    originals = [{"id": name, "about": "Fixture", "way": "more", "when": clause}
                 for name, clause in [("always", {}), ("until", {"until": at + 100002}),
                 ("combined", {"until": at + 100002, "meter": "codex", "above": 90}),
                 *((name, {"meter": name, "above": 70}) for name in ("week", "5h", "codex"))]]
    converted = [when.legacy_lean(row) for row in originals]
    orig_time, orig_meter = leans.now, leans.meter
    mismatches = 0
    try:
        for minute in range(14 * 1440):
            now = at + minute * 60
            pct = (minute % 1020) / 10
            present = minute % 11 not in (0, 1)
            sample = {**reading(pct=pct, seen=now - 1, reset=None), "good_until": now + 60}
            facts = dict.fromkeys(when.LEGACY_METERS.values(), sample) if present else {}
            leans.now = lambda: now
            leans.meter = lambda name: int(pct) if present else None
            mismatches += sum(leans.applies(old) != (when.evaluate_row(new, facts, now)["value"] == "more")
                              for old, new in zip(originals, converted))
    finally:
        leans.now, leans.meter = orig_time, orig_meter
    ok("two weeks at every minute: six Appetite forms, %d differences" % mismatches, mismatches == 0)

    reg = {entry["key"]: entry for entry in json.loads(registry_file.read_bytes())}
    key = "github.comment"
    entry = reg[key]
    synthetic_scope = "/fixture-project"
    old_store = {"global": {key: {"value": "block", "until": at + 220007, "then": "allow"}},
                 "projects": {synthetic_scope: {key: {"value": "allow", "until": at + 820004, "then": "invalid"}}}}
    in_scope = list(when.legacy_policy(old_store, reg))
    library = re.search(r"(?m)^JQ_LIB='([\s\S]+?)\n'", Path(HERE, "pol.sh").read_text())[1]
    instants = list(range(at, at + 14 * 86400, 60))
    legacy = subprocess.run(
        ["jq", "-nc", "--argjson", "store", json.dumps(old_store), "--argjson", "entry", json.dumps(entry),
         "--arg", "project", synthetic_scope, "--argjson", "start", str(at),
         library + 'range(0; 20160) | ($start + . * 60) as $at | [resolve($entry;$store;"";$at).value, '
         'resolve($entry;$store;$project;$at).value]'],
        capture_output=True, text=True, check=True)
    for stamp, line in zip(instants, legacy.stdout.splitlines()):
        global_row, project_row = [when.evaluate_row(row, {}, stamp)["value"] for row in in_scope]
        global_row = global_row or entry["default"]
        actual = [global_row, project_row or global_row]
        mismatches += actual != json.loads(line)
    ok("two weeks at every minute: policy flips, invalid project half and fallback have %d differences" % mismatches,
       len(legacy.stdout.splitlines()) == len(instants) and mismatches == 0)


when_cases()
subprocess.run(["trash", T], capture_output=True)
print("\n%d failed" % len(fails))
sys.exit(1 if fails else 0)

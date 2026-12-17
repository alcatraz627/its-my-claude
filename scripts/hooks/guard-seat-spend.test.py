#!/usr/bin/env python3
"""Checks guard-seat-spend: seats under the line pass silently, the dispatch that crosses
it is blocked with the running total, the owner's typed nonce (and nothing else) lets one
through, landed seats count at real cost once per reply, and unreadable input never blocks.

GUARD_SEAT_SPEND_HOOK points the run at another copy of the hook (used to show the
crossing check fails when the block is taken out)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

os.environ["HOOK_TEST"] = "1"  # keeps hook log rows out of the live ledger
HOOK = os.environ.get("GUARD_SEAT_SPEND_HOOK",
                      os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard-seat-spend.py"))
tmp = tempfile.mkdtemp(prefix="seatspend-")
STATE, PROJ = os.path.join(tmp, "state"), os.path.join(tmp, "projects")
os.makedirs(STATE)


def fake_pol(name, body):
    p = os.path.join(tmp, name)
    with open(p, "w") as f:
        f.write(body)
    return p


POL_UNKNOWN = fake_pol("pol-unknown.sh", "exit 3\n")        # the real answer for a key not yet registered
POL_FIVE = fake_pol("pol-five.sh", "echo 5\n")
POL_BROKEN = fake_pol("pol-broken.sh", "echo not-a-number\n")
passed = failed = 0


def run(payload, pol=POL_UNKNOWN, raw=None):
    env = {**os.environ, "SEAT_SPEND_DIR": STATE, "SEAT_SPEND_PROJECTS": PROJ, "POL_SH": pol,
           "WARN_LOG_STORE": os.path.join(tmp, "warn.jsonl")}
    p = subprocess.run([sys.executable, HOOK], input=raw if raw is not None else json.dumps(payload),
                       capture_output=True, text=True, env=env, timeout=30)
    return p.returncode, p.stdout


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL %s %s" % (name, detail))


def seat(sid, model, effort):
    """An Agent dispatch as the harness sends it, with the seat header the seat tool writes."""
    prompt = "[seat s-20261218-031827-7795] role=worker persona=none provider=claude model=%s effort=%s " \
             "output=/tmp/x.md\n\nGoal: do the thing." % (model, effort)
    return {"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": "Agent",
            "tool_input": {"description": "work", "prompt": prompt, "model": model}}


def bash(sid, command):
    return {"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": "Bash",
            "tool_input": {"command": command}}


def typed(sid, text):
    return {"hook_event_name": "UserPromptSubmit", "session_id": sid, "prompt": text}


def blocked(out):
    return bool(out.strip()) and json.loads(out).get("decision") == "block"


# 1. Under the line: silent, and the dispatches are remembered.
s = "sess-under"
for model, effort in (("sonnet", "medium"), ("opus", "high")):
    rc, out = run(seat(s, model, effort))
    check("under the line passes silently (%s)" % model, rc == 0 and out == "", out)

# 2. The seat that crosses the line is blocked once, with the running total and a nonce.
rc, out = run(seat(s, "opus", "high"))
check("crossing blocks", blocked(out), out)
reason = json.loads(out)["reason"] if blocked(out) else ""
check("block prints the running total", "$22.00" in reason and "running $12.00" in reason, reason)
nonce = (re.search(r"approve spend ([0-9a-f]{8})", reason) or [None, ""])[1]
check("block carries an 8-hex nonce", len(nonce) == 8, reason)
rc, out2 = run(seat(s, "opus", "high"))
check("same nonce on a retry, still held",
      blocked(out2) and ("approve spend " + nonce) in json.loads(out2)["reason"], out2)
state = json.load(open(os.path.join(STATE, ".seat-spend-%s.json" % s)))
check("a held seat is not counted", len(state["dispatches"]) == 2, state)

# 3. Only the owner's exact typed line approves: speed asks and wrong nonces do not.
for text in ("blitz, go faster and just run them all", "approve spend deadbeef", "yes approve it"):
    run(typed(s, text))
    check("not an approval: %r" % text, not os.path.exists(os.path.join(STATE, ".seat-spend-approved-%s" % s)))
rc, out = run(seat(s, "opus", "high"))
check("still held after non-approvals", blocked(out), out)
rc, out = run(typed(s, "ok, approve spend %s" % nonce))
check("typed nonce writes the sentinel", os.path.exists(os.path.join(STATE, ".seat-spend-approved-%s" % s)), out)
rc, out = run(seat(s, "opus", "high"))
check("approved nonce lets the seat through", rc == 0 and out == "", out)
check("approval is consumed", not os.path.exists(os.path.join(STATE, ".seat-spend-approved-%s" % s)))
for n in (32, 42):
    rc, out = run(seat(s, "opus", "high"))
    check("approval raised the line, no second ask at $%d" % n, out == "", out)
rc, out = run(seat(s, "opus", "high"))
check("past the raised line it asks again with a fresh nonce",
      blocked(out) and ("approve spend " + nonce) not in json.loads(out)["reason"], out)

# 4. Policy sets the line; codex runs count; a command that only names them does not.
s = "sess-policy"
rc, out = run(seat(s, "sonnet", "medium"), pol=POL_FIVE)
check("under a policy line of 5 passes", out == "", out)
rc, out = run(seat(s, "opus", "high"), pol=POL_FIVE)
check("policy line of 5 blocks, naming it", blocked(out) and "ask line $5.00" in json.loads(out)["reason"], out)
s = "sess-codex"
rc, out = run(bash(s, "echo codex-gcc exec review; rg review-lane.py notes.md"))
check("a command that only mentions codex-gcc is not a dispatch", out == "", out)
rc, out = run(bash(s, "codex-gcc exec -c model_reasoning_effort=high 'review this'"))
check("codex-gcc is recorded", out == "" and os.path.exists(os.path.join(STATE, ".seat-spend-%s.json" % s)), out)
rc, out = run(bash(s, "python3 /x/review-lane.py review --tier premium"))
rc, out = run(bash(s, "codex-gcc exec -c model_reasoning_effort=high 'again'"))
rc, out = run(bash(s, "codex-gcc exec -c model_reasoning_effort=high 'again'"))
check("codex runs add up to a block", blocked(out) and "$24.00" in json.loads(out)["reason"], out)

# 5. A landed seat counts at its real cost, once per reply (not once per transcript line).
s = "sess-real"
run(seat(s, "opus", "high"))                       # estimate 10, will be replaced by the real 0.90
sub = os.path.join(PROJ, "p", s, "subagents")
os.makedirs(sub)
with open(os.path.join(sub, "agent-a.meta.json"), "w") as f:
    json.dump({"model": "sonnet"}, f)
usage = {"input_tokens": 200000, "output_tokens": 20000, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
with open(os.path.join(sub, "agent-a.jsonl"), "w") as f:
    for _ in range(3):   # one reply written as three lines, each repeating the usage
        f.write(json.dumps({"type": "assistant", "timestamp": "2026-12-18T01:00:00Z",
                            "message": {"id": "m1", "usage": usage}}) + "\n")
old = time.time() - 1000
os.utime(os.path.join(sub, "agent-a.jsonl"), (old, old))
run(seat(s, "opus", "xhigh"))                      # 0.90 real + 16 estimate = 16.90, under 20
rc, out = run(seat(s, "opus", "xhigh"))
check("landed seat counts at real cost, once per reply",
      blocked(out) and "running $16.90" in json.loads(out)["reason"], out)

# 6. Unreadable input never blocks.
for name, kw in (("empty stdin", {"payload": None, "raw": ""}), ("not json", {"payload": None, "raw": "{oops"}),
                 ("a list", {"payload": None, "raw": "[1,2]"}),
                 ("tool_input a string", {"payload": {"tool_name": "Agent", "tool_input": "x", "session_id": "m1"}}),
                 ("tool_input null", {"payload": {"tool_name": "Agent", "tool_input": None, "session_id": "m2"}}),
                 ("no session id", {"payload": {"tool_name": "Agent", "tool_input": {"prompt": "hi"}}}),
                 ("unrelated tool", {"payload": {"tool_name": "Read", "tool_input": {"file_path": "/x"}, "session_id": "m3"}}),
                 ("prompt not a string", {"payload": {"hook_event_name": "UserPromptSubmit", "prompt": 7, "session_id": "m4"}}),
                 ("broken policy answer", {"payload": seat("m5", "sonnet", "low"), "pol": POL_BROKEN})):
    payload = kw.pop("payload")
    rc, out = run(payload, **kw)
    check("malformed never blocks: " + name, rc == 0 and not blocked(out), out)

print("seat-spend: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)

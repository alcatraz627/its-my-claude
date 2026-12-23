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
FIVE_DIR = os.path.join(tmp, "proj-five")   # a project whose own override sets the line to 5 (global is 20)
POL_BY_CWD = fake_pol("pol-by-cwd.sh", 'case "$*" in *"--cwd %s"*) echo 5;; *) echo 20;; esac\n' % FIVE_DIR)
passed = failed = 0


def with_mode(pol, mode):
    """A policy stand-in that answers seats.spend_gate with MODE and leaves every other key to POL.
    mode None answers like a key the owner never set, so the hook's own default applies."""
    answer = 'exit 3' if mode is None else 'echo %s' % mode
    return fake_pol("pol-%s-%s.sh" % (os.path.basename(pol), mode),
                    'case "$*" in *seats.spend_gate*) %s;; *) exec bash %s "$@";; esac\n' % (answer, pol))


def run(payload, pol=POL_UNKNOWN, raw=None, mode="block"):
    pol = with_mode(pol, mode)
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


def seat(sid, model, effort, desc="work", cwd=None, goal="do the thing."):
    """An Agent dispatch as the harness sends it, with the seat header the seat tool writes."""
    prompt = "[seat s-20261218-031827-7795] role=worker persona=none provider=claude model=%s effort=%s " \
             "output=/tmp/x.md\n\nGoal: %s" % (model, effort, goal)
    p = {"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": "Agent",
         "tool_input": {"description": desc, "prompt": prompt, "model": model}}
    if cwd:
        p["cwd"] = cwd
    return p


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
for text in ("blitz, go faster and just run them all", "approve spend deadbeef", "yes approve it",
             "do not approve spend %s" % nonce, "ok, approve spend %s" % nonce,
             "ok\n```\napprove spend %s\n```\n" % nonce, "> approve spend %s" % nonce,
             "don't\napprove spend %s" % nonce, "No, decline it:\n```\napprove spend %s\n```" % nonce):
    run(typed(s, text))
    check("not an approval: %r" % text, not os.path.exists(os.path.join(STATE, ".seat-spend-approved-%s" % s)))
rc, out = run(seat(s, "opus", "high"))
check("still held after non-approvals", blocked(out), out)
rc, out = run(typed(s, "thanks\napprove spend %s\n" % nonce))
check("typed nonce alone on a line writes the sentinel", os.path.exists(os.path.join(STATE, ".seat-spend-approved-%s" % s)), out)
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
run(seat(s, "opus", "high"))                       # estimate 10, will be replaced by the real 0.60
sub = os.path.join(PROJ, "p", s, "subagents")
os.makedirs(sub)
with open(os.path.join(sub, "agent-a.meta.json"), "w") as f:
    json.dump({"model": "sonnet", "description": "work"}, f)
usage = {"input_tokens": 200000, "output_tokens": 20000, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
with open(os.path.join(sub, "agent-a.jsonl"), "w") as f:
    for _ in range(3):   # one reply written as three lines, each repeating the usage
        f.write(json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "message": {"id": "m1", "usage": usage}}) + "\n")
old = time.time() - 1000
os.utime(os.path.join(sub, "agent-a.jsonl"), (old, old))
run(seat(s, "opus", "xhigh"))                      # 0.60 real + 16 estimate = 16.60, under 20
rc, out = run(seat(s, "opus", "xhigh"))
check("landed seat counts at real cost, once per reply",
      blocked(out) and "running $16.60" in json.loads(out)["reason"], out)

# 5a. A seat that ends on an error message still counts at the price of the model that did the work.
s = "sess-error-end"
sub = os.path.join(PROJ, "p", s, "subagents")
os.makedirs(sub)
with open(os.path.join(sub, "agent-e.meta.json"), "w") as f:
    json.dump({"model": "sonnet", "description": "work"}, f)
run(seat(s, "sonnet", "high"))
with open(os.path.join(sub, "agent-e.jsonl"), "w") as f:
    for ident, model, used in (("m1", "claude-sonnet-5", {**usage, "input_tokens": 2000000}), ("m2", "<synthetic>", {k: 0 for k in usage})):
        f.write(json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "message": {"id": ident, "model": model, "usage": used}}) + "\n")
os.utime(os.path.join(sub, "agent-e.jsonl"), (old, old))
run(seat(s, "opus", "xhigh"))
rc, out = run(seat(s, "opus", "xhigh"))
check("a seat that ends on an error message is not free", "running $4.20" in out, out)

# 5b. An approval covers the one seat it was asked about, not a dearer one.
# (The phrase itself must be alone on a line: see the "do not approve spend" case in section 3.)
s = "sess-bound"
run(seat(s, "opus", "xhigh", desc="first"))                          # 16, under the line
rc, out = run(seat(s, "opus", "medium", desc="small"))               # 22 > 20, held
check("bound: the small seat is held", blocked(out), out)
n1 = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(out)["reason"]) or [None, ""])[1] if blocked(out) else ""
run(typed(s, "approve spend %s" % n1))
rc, out = run(seat(s, "fable", "xhigh", desc="big"))                 # a dearer seat tries to use that approval
check("an approval does not release a different, dearer seat", blocked(out), out)
check("the dearer seat gets its own nonce", blocked(out) and ("approve spend " + n1) not in json.loads(out)["reason"], out)
state = json.load(open(os.path.join(STATE, ".seat-spend-%s.json" % s)))
check("the dearer seat was not counted", len(state["dispatches"]) == 1, state)
n2 = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(out)["reason"]) or [None, ""])[1] if blocked(out) else ""
run(typed(s, "approve spend %s" % n2))
rc, out = run(seat(s, "fable", "xhigh", desc="big"))
check("the dearer seat runs on its own approval", rc == 0 and out == "", out)

# 5c. The project's own policy line applies: global 20, this project 5.
s = "sess-cwd"
rc, out = run(seat(s, "opus", "high", cwd=FIVE_DIR), pol=POL_BY_CWD)
check("a project line of 5 blocks a 10 seat", blocked(out) and "ask line $5.00" in json.loads(out)["reason"], out)
rc, out = run(seat("sess-cwd2", "opus", "high", cwd=os.path.join(tmp, "other")), pol=POL_BY_CWD)
check("another project keeps the global line of 20", out == "", out)

# 5d. A finished seat nobody dispatched must not stand in for a new dispatch's reservation.
s = "sess-identity"
sub = os.path.join(PROJ, "p", s, "subagents")
os.makedirs(sub)
with open(os.path.join(sub, "agent-old.meta.json"), "w") as f:
    json.dump({"model": "sonnet", "description": "old untracked seat"}, f)
with open(os.path.join(sub, "agent-old.jsonl"), "w") as f:
    f.write(json.dumps({"type": "assistant", "timestamp": "2026-12-18T00:00:00Z",
                        "message": {"id": "o1", "usage": {"input_tokens": 200000, "output_tokens": 20000}}}) + "\n")
old = time.time() - 1000
os.utime(os.path.join(sub, "agent-old.jsonl"), (old, old))
run(seat(s, "opus", "xhigh", desc="new seat"))                       # 16 reserved, no transcript yet
rc, out = run(seat(s, "sonnet", "xhigh", desc="another"))            # 0.60 + 16 + 6 = 22.60
check("an older seat's transcript does not replace a new reservation",
      blocked(out) and "running $16.60" in json.loads(out)["reason"], out)

# 5e. Read-only codex-gcc verbs are not seats.
s = "sess-codex-ro"
for verb in ("status", "gate --fresh", "map", "status --hours 3", "status", "status"):
    rc, out = run(bash(s, "codex-gcc " + verb))
    check("codex-gcc %s is not charged" % verb, out == "", out)
check("no codex seat was recorded", not os.path.exists(os.path.join(STATE, ".seat-spend-%s.json" % s)))

# 5f. Round 2: one more way each of these slipped past the line.
# Same description, model and effort but a different prompt is a different seat.
s = "sess-prompt"
run(seat(s, "opus", "xhigh", desc="first"))
rc, out = run(seat(s, "opus", "medium", desc="Check release", goal="review the macOS release notes"))
check("prompt: the macOS review is held", blocked(out), out)
n = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(out)["reason"]) or [None, ""])[1] if blocked(out) else ""
run(typed(s, "approve spend %s" % n))
rc, out = run(seat(s, "opus", "medium", desc="Check release", goal="review the Linux release notes"))
check("an approval for one prompt does not release another with the same description", blocked(out), out)

# Two held seats each keep their own approval line.
s = "sess-two-held"
run(seat(s, "opus", "xhigh", desc="first"))
rc, outa = run(seat(s, "opus", "medium", desc="A"))
rc, outb = run(seat(s, "opus", "medium", desc="B"))
na = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(outa)["reason"]) or [None, ""])[1] if blocked(outa) else ""
nb = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(outb)["reason"]) or [None, ""])[1] if blocked(outb) else ""
check("two held seats get different lines", na and nb and na != nb, (outa, outb))
run(typed(s, "approve spend %s" % na))
rc, out = run(seat(s, "opus", "medium", desc="A"))
check("the first seat's line still works after a second was held", rc == 0 and out == "", out)

# A dispatch recorded without a description (before descriptions were kept) is replaced by its real cost.
s = "sess-legacy"
with open(os.path.join(STATE, ".seat-spend-%s.json" % s), "w") as f:
    json.dump({"dispatches": [{"ts": time.time() - 100, "kind": "agent", "model": "opus", "effort": "xhigh", "est": 16.0}]}, f)
sub = os.path.join(PROJ, "p", s, "subagents")
os.makedirs(sub)
with open(os.path.join(sub, "agent-l.meta.json"), "w") as f:
    json.dump({"model": "sonnet", "description": "some earlier seat"}, f)
with open(os.path.join(sub, "agent-l.jsonl"), "w") as f:
    f.write(json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 50)),
                        "message": {"id": "l1", "usage": {"input_tokens": 200000, "output_tokens": 20000}}}) + "\n")
old = time.time() - 1000
os.utime(os.path.join(sub, "agent-l.jsonl"), (old, old))
rc, out = run(seat(s, "sonnet", "xhigh", desc="next"))   # 0.60 real + 6 = 6.60, not 16 + 0.60 + 6
check("a finished seat with no recorded description counts once, at its real cost", out == "", out)

# An approval raised in one project does not raise another project's line.
s = "sess-scope"
PROJ_A = os.path.join(tmp, "proj-a")
run(seat(s, "opus", "xhigh", desc="first", cwd=PROJ_A), pol=POL_BY_CWD)
rc, out = run(seat(s, "opus", "medium", desc="more", cwd=PROJ_A), pol=POL_BY_CWD)
na = (re.search(r"approve spend ([0-9a-f]{8})", json.loads(out)["reason"]) or [None, ""])[1] if blocked(out) else ""
run(typed(s, "approve spend %s" % na), pol=POL_BY_CWD)
rc, out = run(seat(s, "opus", "medium", desc="more", cwd=PROJ_A), pol=POL_BY_CWD)
check("project A's approval lets its own seat through", out == "", out)
rc, out = run(seat(s, "sonnet", "medium", desc="other project", cwd=FIVE_DIR), pol=POL_BY_CWD)
check("that approval does not raise a project whose line is 5", blocked(out) and "ask line $5.00" in json.loads(out)["reason"], out)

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

# The owner's default (2026-12-18): crossing the line notes the total and the seat runs, so an
# away owner never stalls the queue. The note comes again only a full line's worth later.
for seat_model, seat_effort in (("sonnet", "medium"), ("opus", "high")):
    run(seat("nd1", seat_model, seat_effort), mode=None)
rc, out = run(seat("nd1", "opus", "high"), mode=None)
check("by default a crossing seat runs, never blocked", rc == 0 and not blocked(out), out)
check("and the agent is told the total to report", "about $22.00" in out and "Say that total" in out, out)
check("the seat that ran is counted",
      len(json.load(open(os.path.join(STATE, [f for f in os.listdir(STATE) if "nd1" in f and f.endswith(".json")][0])))
          .get("dispatches", [])) == 3)
rc, out = run(seat("nd1", "sonnet", "medium"), mode=None)
check("the next small seat under the raised line is silent", rc == 0 and out == "", out)
for seat_model, seat_effort in (("sonnet", "medium"), ("opus", "high"), ("opus", "high")):
    rc, out = run(seat("off1", seat_model, seat_effort), mode="off")
check("off says nothing and blocks nothing", rc == 0 and out == "", out)

# A line made tighter counts at once, for a session that already passed the old one.
for _ in range(3):
    rc, out = run(seat("tight1", "opus", "high"), mode=None)
check("the old line of 20 was noted at $30", "about $30.00" in out, out)
rc, out = run(seat("tight1", "opus", "high"), pol=POL_FIVE, mode=None)
check("a new line of 5 is noted at $40, not at $50", "about $40.00" in out and "past the $35.00 line" in out, out)

print("seat-spend: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)

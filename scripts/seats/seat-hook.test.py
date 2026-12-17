"""Feeds seat-hook.py the Agent PreToolUse/PostToolUse JSON Claude Code sends.

Run: python3 ~/.claude/scripts/seats/seat-hook.test.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

T = tempfile.mkdtemp(prefix="seathook-")
ENV = dict(os.environ, SEATS_DIR=T, SEATS_DOMAIN=os.path.join(T, "d"), SEAT_HINT_DIR=T)
OUT = os.path.join(T, "report.md")
sid = "s-20261010-200000-abcd"
with open(os.path.join(T, sid + ".json"), "w") as f:
    json.dump({"id": sid, "role": "reviewer", "provider": "claude", "model": "sonnet", "persona": "",
               "output": OUT, "state": "composed", "feedback": []}, f)


def hook(event, prompt, background=False, session="sessAAAA-1111"):
    inp = {"hook_event_name": event, "tool_name": "Agent", "session_id": session,
           "tool_input": {"prompt": prompt, "run_in_background": background}}
    return subprocess.run([sys.executable, os.path.join(HERE, "seat-hook.py")], input=json.dumps(inp),
                          capture_output=True, text=True, env=ENV)


def seat_record():
    with open(os.path.join(T, sid + ".json")) as f:
        return json.load(f)


r = hook("PreToolUse", "Review the diff please")
expect("an unseated dispatch gets a warning, not a block",
       "no seat header" in r.stdout and '"block"' not in r.stdout and r.returncode == 0)
r2 = hook("PreToolUse", "Another unseated dispatch, same session")
expect("a second unseated dispatch in the same session gets no hint", r2.stdout == "" and r2.returncode == 0)
r3 = hook("PreToolUse", "A third one", session="sessAAAA-1111")
expect("a third stays quiet too", r3.stdout == "")
rb = hook("PreToolUse", "An unseated dispatch in a different session", session="sessBBBB-2222")
expect("the first unseated dispatch of another session still gets the hint", "no seat header" in rb.stdout)
rn = hook("PreToolUse", "No session id at all", session="")
expect("a dispatch with no session id hints once, then stays quiet",
       "no seat header" in rn.stdout and hook("PreToolUse", "again", session="").stdout == "")
rows = [json.loads(line) for line in open(os.path.join(T, "dispatch.jsonl"))]
expect("every unseated dispatch is still logged, with warned true only where the hint showed",
       [x["warned"] for x in rows] == [True, False, False, True, True, False])
hook("PreToolUse", "[seat %s] role=reviewer\nthe prompt" % sid)
expect("a seated dispatch marks the record dispatched", seat_record()["state"] == "dispatched")
open(OUT, "w").close()
hook("PostToolUse", "[seat %s] role=reviewer\nthe prompt" % sid)
expect("the return lands the seat, ok because its output exists",
       seat_record()["state"] == "landed" and seat_record()["outcome"] == "ok")
r = subprocess.run([sys.executable, os.path.join(HERE, "seat-hook.py")], input="garbage",
                   capture_output=True, text=True, env=ENV)
expect("bad input never fails the tool call", r.returncode == 0)

# SubagentStop: a finishing seat with empty read receipts is held once, then let through.
GUIDE = os.path.join(T, "guide.md")
STUB = ("## Read receipts\n\n| source | quoted line |\n|---|---|\n| %s | |\n" % GUIDE)
RSID = "s-20261218-100000-beef"
ROUT = os.path.join(T, "receipts-report.md")
with open(GUIDE, "w") as f:
    f.write("Always run the migration before the deploy.\n")
with open(os.path.join(T, RSID + ".json"), "w") as f:
    json.dump({"id": RSID, "role": "reviewer", "provider": "claude", "model": "sonnet", "output": ROUT,
               "must_read": [GUIDE], "state": "dispatched", "feedback": []}, f)
with open(ROUT, "w") as f:
    f.write(STUB)
SESS = os.path.join(T, "sess")
os.makedirs(os.path.join(SESS, "subagents"))
with open(os.path.join(SESS, "subagents", "agent-a1.jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "[seat %s] role=reviewer\ngo" % RSID}}) + "\n")
with open(os.path.join(SESS, "subagents", "agent-a2.jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "an unseated prompt"}}) + "\n")


def stop(agent="a1", explicit=False):
    inp = {"hook_event_name": "SubagentStop", "session_id": "x", "agent_id": agent, "stop_hook_active": False,
           "transcript_path": SESS + ".jsonl"}
    if explicit:
        inp["agent_transcript_path"] = os.path.join(SESS, "subagents", "agent-%s.jsonl" % agent)
    return subprocess.run([sys.executable, os.path.join(HERE, "seat-hook.py")], input=json.dumps(inp),
                          capture_output=True, text=True, env=ENV)


r = stop()
expect("a seat with empty receipt rows is blocked once, in one line naming the source",
       r.returncode == 0 and json.loads(r.stdout)["decision"] == "block" and GUIDE in r.stdout
       and "\n" not in r.stdout.strip())
r = stop()
expect("the second finish is let through with a note, not a block",
       '"block"' not in r.stdout and "empty read receipt" in json.loads(r.stdout)["systemMessage"])
expect("and the record keeps what was empty for landing",
       json.load(open(os.path.join(T, RSID + ".json")))["receipts_empty_at_stop"] == [GUIDE])
expect("a third finish is silent", stop().stdout == "")
os.remove(os.path.join(T, RSID + ".stopblock"))
os.remove(os.path.join(T, RSID + ".stoppass"))
with open(ROUT, "w") as f:
    f.write(STUB.replace("| %s | |" % GUIDE, '| %s | "Always run the migration before the deploy." |' % GUIDE))
expect("a signed receipt row is not held", stop(explicit=True).stdout == "")
with open(ROUT, "w") as f:
    f.write(STUB)
expect("an agent whose transcript has no seat header is not held", stop("a2", explicit=True).stdout == "")
r = stop(explicit=True)
expect("the agent is found from its own transcript path too", '"block"' in r.stdout)
with open(os.path.join(T, RSID + ".json")) as f:
    rec_r = json.load(f)
rec_r.pop("must_read")  # no sources, so only the hook's own stub check can make this partial
rec_r.update(stub_sha=hashlib.sha256(STUB.encode()).hexdigest(), state="dispatched")
with open(os.path.join(T, RSID + ".json"), "w") as f:
    json.dump(rec_r, f)
hook("PostToolUse", "[seat %s] role=reviewer\nthe prompt" % RSID)
expect("a foreground return that left only the stub lands partial, never ok",
       json.load(open(os.path.join(T, RSID + ".json")))["outcome"] == "partial")
finish()

"""Exercises the seat tool end to end in a temp folder.

Run: python3 ~/.claude/scripts/seats/seat.test.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

SEAT = os.environ.get("SEAT_BIN") or os.path.join(HERE, "seat")   # SEAT_BIN: run the checks against a mutated copy
T = tempfile.mkdtemp(prefix="seat-test-")
ENV = dict(os.environ, SEATS_DIR=os.path.join(T, "seats"), SEATS_DOMAIN=os.path.join(T, "domain"))
TARGET = os.path.join(T, "target.py")
with open(TARGET, "w") as f:
    f.write("".join("line %d\n" % i for i in range(1, 40)))
OUT = os.path.join(T, "out", "report.md")

GOOD = """## Goal
Find every way the relay loop can stop while its child is still alive. A fix will not be trusted until every path to that state is known.

## Background
- The loop ended mid-session once on 2026-10-10.
- Its finally block restores the terminal and then waits.
- The cause was a pyte IndexError on an overwritten wide glyph.

## Inputs
%s:10-20 the relay loop and its exit paths
%s the whole file for context on imports

## Constraints
none: this is a read-only investigation with no owner rules attached

## Scope
Do: read the code and run probes against a dummy child.
Do not: edit the file under review.

## Method
1. List each exit path in the loop.
2. Write and run a probe for each path.

## Deliverable
A table of exit paths written to %s

## Done when
- Every exit path is in the table.
- Each row has a probe that was actually run, with its output.

## Return
The row count and any path you could not trigger, and why.
""" % (TARGET, TARGET, OUT)


def run_seat(*args):
    return subprocess.run([sys.executable, SEAT] + list(args), capture_output=True, text=True, env=ENV, cwd=T)


def brief_file(name, text):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write(text)
    return p


thin = brief_file("thin.md", "## Goal\nReview the changes.\n\n## Deliverable\nreport back\n")
r = run_seat("compose", thin, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
expect("a thin brief is refused", r.returncode == 1)
expect("the refusal names each missing section", "Background: missing" in r.stderr and "Done when: missing" in r.stderr)
expect("a refusal is logged for the weekly review", os.path.exists(os.path.join(T, "seats", "refusals.jsonl")))

good = brief_file("good.md", GOOD)
r = run_seat("compose", good, "--role", "reviewer", "--model", "sonnet", "--persona", "skeptical-reviewer", "--no-cold-read")
expect("a complete brief composes", r.returncode == 0)
p = r.stdout
expect("the prompt opens with the seat header", p.startswith("[seat s-") and "role=reviewer" in p and "output=" + OUT in p)
expect("the persona file is included", "skeptical" in p.lower())
ex = p.split("## Excerpts")[1].split("# Scope")[0] if "## Excerpts" in p else ""
expect("input excerpts are attached at the named lines", "line 10\n" in ex and "line 21\n" not in ex)
expect("the five dispatch clauses are present", "Do NOT spawn sub-agents" in p and "One command per Bash call" in p)
expect("the reviewer playbook is present", "findings ledger" in p)
sid = p.split()[1].rstrip("]")
expect("a record is written", os.path.exists(os.path.join(T, "seats", sid + ".json")))

# With no --effort, the record says what will really run: the model's own saved level, else the general one.
ENV["SEAT_SETTINGS"] = brief_file("settings.json", json.dumps({
    "effortLevel": "low", "modelSettings": {"claude-sonnet-5-6": {"effortLevel": "high"}}}))
for model, want in (("sonnet", "high"), ("haiku", "low")):
    r = run_seat("compose", good, "--role", "reviewer", "--model", model, "--no-cold-read")
    with open(os.path.join(T, "seats", r.stdout.split()[1].rstrip("]") + ".json")) as f:
        expect("a %s seat with no --effort is recorded at %s" % (model, want), json.load(f).get("effort") == want)

named = brief_file("topic.md", GOOD.replace("## Goal\n", "## Goal\nFollow gcc::cli for this. ", 1).replace(OUT, os.path.join(T, "topic-out.md")))
r = run_seat("compose", named, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
reads = r.stdout.split("# Sources you must read")[1].split("\n# ")[0] if "# Sources you must read" in r.stdout else ""
expect("a brief that names gcc::cli lists that topic's guides to read",
       "conventions/cli-tui-standard.md" in reads and "conventions/tui-handbook.md" in reads)

r = run_seat("compose", good, "--role", "judge", "--model", "sonnet", "--no-cold-read")
expect("a judge does not see the background", "What we already know" not in r.stdout and "pyte IndexError" not in r.stdout)
r = run_seat("compose", good, "--role", "worker", "--model", "sonnet", "--no-cold-read")
expect("a worker without --scope is refused", r.returncode == 2)
r = run_seat("compose", thin, "--role", "builder", "--model", "sonnet", "--no-cold-read")
expect("a wrong role, a missing scope and a thin brief are all named in one refusal",
       r.returncode == 2 and all(w in r.stderr for w in ("--role", "--scope", "Background: missing")))
r = run_seat("compose", good, "--role", "reviewer", "--model", "gpt-6.2-sol", "--provider", "codex", "--no-cold-read")
expect("a codex seat prints the codex-gcc command", "codex-gcc exec --no-brief --model gpt-6.2-sol" in r.stdout)
expect("the codex command starts with a launcher that exists", os.path.isfile(r.stdout.split("run:\n")[1].split(" exec ")[0]))

# Outside models: a stand-in lm records how it was called and answers, or fails when told to.
FAKE_LM = os.path.join(T, "fake-lm")
LM_CALLS = os.path.join(T, "lm-calls.txt")
with open(FAKE_LM, "w") as f:
    f.write("#!/bin/bash\nprintf '%%s\\n' \"$@\" >> %s\n"
            "[[ -f %s/lm-fail ]] && { echo 'gemini_unavailable' >&2; exit 1; }\n"
            "[[ $1 == agent && $2 == wake ]] && { cat %s/wake.json; exit 0; }\n"
            "[[ $1 == agent ]] && { echo '{\"ok\": true, \"run\": \"run-77\", \"answer\": \"the agent report\"}'; exit 0; }\n"
            "echo '{\"ok\": true, \"text\": \"| source | line |\\\\nreceipt row\\\\nthe report\", \"model\": \"gemini-4-neon\"}'\n"
            % (LM_CALLS, T, T))
os.chmod(FAKE_LM, 0o755)
ENV["SEAT_LM"] = FAKE_LM
# A stand-in claude-ipc: never the real broker. It logs calls and serves the inbox from a file.
FAKE_IPC = os.path.join(T, "fake-ipc")
IPC_CALLS = os.path.join(T, "ipc-calls.txt")
INBOX = os.path.join(T, "inbox.json")
with open(FAKE_IPC, "w") as f:
    f.write("#!/bin/bash\nprintf '%%s\\n' \"$@\" >> %s\n"
            "if [[ $1 == inbox ]]; then cat %s 2>/dev/null || echo '{\"messages\": []}'; fi\n" % (IPC_CALLS, INBOX))
os.chmod(FAKE_IPC, 0o755)
ENV["SEAT_IPC"] = FAKE_IPC
OUT2 = os.path.join(T, "out", "outside.md")
outside = brief_file("outside.md", GOOD.replace(OUT, OUT2))
r = run_seat("compose", outside, "--role", "reviewer", "--model", "neon", "--provider", "gemini",
             "--must-read", TARGET, "--no-cold-read")
expect("an outside-model seat composes and points at seat run", r.returncode == 0 and "seat run s-" in r.stdout)
osid = r.stdout.split("seat ")[1].split()[0]
orec = json.load(open(os.path.join(T, "seats", osid + ".json")))
pack = open(orec["pack"]).read()
expect("its pack carries the prompt and each must-read source in full",
       "[seat " + osid in pack and "## Source: " + TARGET in pack and "line 39" in pack)
expect("and tells the model its answer is the report", "Your whole answer is saved" in pack and OUT2 in pack)
r = run_seat("run", osid)
calls = open(LM_CALLS).read().split("\n")
expect("seat run asks lm with the pack as the file and the seat's model",
       r.returncode == 0 and "--file" in calls and orec["pack"] in calls and "neon" in calls)
expect("and saves the answer as the seat's output", "the report" in open(OUT2).read())
expect("the record says it returned", json.load(open(os.path.join(T, "seats", osid + ".json")))["state"] == "returned")

open(LM_CALLS, "w").close()
run_seat("ask", osid, "which line?")
r = run_seat("ask", osid, "and the second?")
calls = open(LM_CALLS).read().split("\n")
expect("a gemini follow-up loads the seat's session once, then only asks",
       r.returncode == 0 and calls.count("ingest") == 1 and calls.count("ask") == 2 and "seat-" + osid in calls)
expect("each follow-up is added to the seat's report", open(OUT2).read().count("## Follow-up:") == 2)

ipc = open(IPC_CALLS).read().split("\n")
expect("a returned seat gets a mailbox under its own id", "register" in ipc and osid in ipc and "--service" in ipc)
posts = [ipc[i + 1:i + 9] for i, w in enumerate(ipc) if w == "post"]
expect("its answer and each follow-up go on its board topic, posted as the seat",
       len(posts) == 3 and all("seat-" + osid in p and osid == p[p.index("--from") + 1] for p in posts))
json.dump({"messages": [{"id": "msg-q1", "kind": "query", "fromAlias": "peer", "body": "is line 36 the bug?"}]},
          open(INBOX, "w"))
open(IPC_CALLS, "w").close()
r = run_seat("mail", osid)
ipc = open(IPC_CALLS).read().split("\n")
expect("seat mail answers a question and replies to it as the seat",
       r.returncode == 0 and "reply" in ipc and "msg-q1" in ipc and ipc[ipc.index("--from") + 1] == osid)
expect("and the question is added to the report", "## Follow-up: is line 36 the bug?" in open(OUT2).read())
os.remove(INBOX)

open(os.path.join(T, "lm-fail"), "w").close()
r = run_seat("compose", outside, "--role", "reviewer", "--model", "neon", "--provider", "gemini", "--no-cold-read")
fsid = r.stdout.split("seat ")[1].split()[0]
os.remove(OUT2)
r = run_seat("run", fsid)
expect("a model that answers nothing fails the run and writes no output",
       r.returncode == 1 and not os.path.exists(OUT2)
       and json.load(open(os.path.join(T, "seats", fsid + ".json")))["state"] == "failed")
os.remove(os.path.join(T, "lm-fail"))

secret = os.path.join(T, "api-token.txt")
open(secret, "w").write("not really a token\n")
r = run_seat("compose", outside, "--role", "reviewer", "--model", "neon", "--provider", "gemini",
             "--must-read", secret, "--no-cold-read")
expect("a secret-shaped source is never packed", r.returncode == 1 and "secret-shaped" in r.stderr)

open(LM_CALLS, "w").close()
r = run_seat("compose", outside, "--role", "reviewer", "--model", "qwen-local", "--provider", "local", "--no-cold-read")
lsid = r.stdout.split("seat ")[1].split()[0]
run_seat("run", lsid)
calls = open(LM_CALLS).read().split("\n")
expect("a local seat runs as an lm agent with the answer check lm requires",
       "agent" in calls and "--check" in calls and any(c.endswith("answer-not-empty.sh") for c in calls))
expect("and speaks on claude-ipc under its own seat id", calls[calls.index("--ipc") + 1] == lsid)
expect("and takes no helper models from the owner's lm settings", calls[calls.index("--helpers") + 1] == "none")
open(LM_CALLS, "w").close()
r = run_seat("ask", lsid, "more?")
expect("a follow-up to an agent seat is the next turn of the run lm kept",
       r.returncode == 0 and open(LM_CALLS).read().split("\n")[:4] == ["agent", "continue", "run-77", "more?"])
WAKE = os.path.join(T, "wake.json")
json.dump({"ok": False, "handled": [
    {"id": "msg-a", "from": "peer", "result": "passed", "exit": 0, "answer": "told peer: yes"},
    {"id": "msg-b", "from": "peer", "result": "failed", "exit": 1, "answer": ""}]}, open(WAKE, "w"))
open(IPC_CALLS, "w").close()
r = run_seat("mail", lsid)
ipc = open(IPC_CALLS).read().split("\n")
expect("seat mail wakes an agent seat and keeps its answer on the report",
       "answered msg-a" in r.stdout and "told peer: yes" in open(OUT2).read())
expect("only the mail it failed on gets an error reply, so the sender is not left waiting",
       r.returncode == 1 and ipc.count("reply") == 1 and "msg-b" in ipc and "msg-a" not in ipc)
r = run_seat("compose", outside, "--role", "reviewer", "--model", "neon", "--provider", "opencode", "--no-cold-read")
r = run_seat("ask", r.stdout.split("seat ")[1].split()[0], "more?")
expect("an agent seat that never ran refuses a follow-up", r.returncode == 2 and "no kept run" in r.stderr)

r = run_seat("land", sid, "--outcome", "ok")
expect("landing without the output file warns and fails", r.returncode == 1 and "output file missing" in r.stdout)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").close()
expect("landing with the output file passes", run_seat("land", sid, "--outcome", "ok").returncode == 0)
run_seat("feedback", sid, "--prompt", "thin", "--persona", "fit", "--note", "brief lacked the test command")
w = json.loads(run_seat("weekly", "--json").stdout)
expect("weekly counts the feedback", w["prompt_quality"].get("thin") == 1 and bool(w["notes"]))
expect("weekly counts the thin sections from refusals", any(x.startswith("Background") for x in w["refusals"]))
ev = [json.loads(l) for l in open(os.path.join(T, "domain", "events.jsonl"))]
expect("i-dream gets dispatch, land and feedback events", {"dispatch", "land", "feedback"} <= {e["kind"] for e in ev})

# Read receipts: a seat with must-read sources lands partial unless each source has a verified receipt.
GUIDE = os.path.join(T, "guide.md")
with open(GUIDE, "w") as f:
    f.write("# Guide\nAlways run the migration before the deploy.\nNever skip the smoke test after a release.\n")
RBRIEF = brief_file("receipt.md", GOOD.replace("## Return", "## Must read\n%s\n\n## Return" % GUIDE)
                    .replace("A table of exit paths", "A table of exit paths and a receipt per source"))
ROUT = OUT  # the deliverable path every GOOD-based seat writes


def receipt_seat(brief=RBRIEF):
    r = run_seat("compose", brief, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
    return r, r.stdout.split()[1].rstrip("]")


def land_with(report):
    r, rsid = receipt_seat()
    with open(ROUT, "w") as f:
        f.write(report)
    return r, run_seat("land", rsid, "--outcome", "ok"), rsid


r, rsid = receipt_seat()
expect("a must-read source adds the receipt clause and lists the source",
       "read receipt" in r.stdout and "# Sources you must read" in r.stdout and GUIDE in r.stdout)
expect("the sources are stored on the record", json.loads(run_seat("show", rsid).stdout)["must_read"] == [GUIDE])
_, l, _ = land_with('Receipts\n- %s: "Never skip the smoke test after a release."\n' % GUIDE)
expect("a verified receipt lands ok", l.returncode == 0 and "landed " in l.stdout and ": ok" in l.stdout)
_, l, _ = land_with("No receipts here, only findings.\n")
expect("a missing receipt row lands partial with a non-zero exit",
       l.returncode == 1 and ": partial" in l.stdout and "no receipt row" in l.stdout)
_, l, _ = land_with('- %s: NOT OPENED: ran out of time, but "Never skip the smoke test after a release."\n' % GUIDE)
expect("a NOT OPENED row lands partial with a non-zero exit",
       l.returncode == 1 and ": partial" in l.stdout and "NOT OPENED" in l.stdout)
_, l, _ = land_with('- %s: "This line was invented by the agent."\n' % GUIDE)
expect("a quote that is not in the source fails", l.returncode == 1 and "not found in the source" in l.stdout)
_, l, _ = land_with("- %s: the guide says to be careful\n" % GUIDE)
expect("a row with no quoted line fails", l.returncode == 1 and "no quoted line" in l.stdout)
BRIEF_QUOTE = "Always run the migration before the deploy."
rb = brief_file("receipt-leak.md", GOOD.replace("- The loop ended mid-session", "- Hint: %s\n- The loop ended mid-session" % BRIEF_QUOTE)
                .replace("## Return", "## Must read\n%s\n\n## Return" % GUIDE))
r, rsid2 = receipt_seat(rb)
with open(ROUT, "w") as f:
    f.write('- %s: "%s"\n' % (GUIDE, BRIEF_QUOTE))
l = run_seat("land", rsid2, "--outcome", "ok")
expect("a quote copied from the brief fails", l.returncode == 1 and "also in the seat's brief" in l.stdout)
r = run_seat("compose", brief_file("receipt-missing.md", GOOD.replace("## Return", "## Must read\n/no/such/guide.md\n\n## Return")),
             "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
expect("a must-read path that does not exist is refused", r.returncode == 1 and "Must read: path does not exist" in r.stderr)
with open(ROUT, "w") as f:
    f.write("report with no receipts at all\n")
expect("a seat with no recorded sources lands as before", run_seat("land", sid, "--outcome", "ok").returncode == 0)

import importlib.machinery, importlib.util  # noqa: E401,E402
_loader = importlib.machinery.SourceFileLoader("seat_mod", SEAT)
_mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("seat_mod", _loader))
_loader.exec_module(_mod)
expect("a deliverable path followed by a colon is read without it",
       _mod.output_path({"Deliverable": "/tmp/x/integrations.md: the caller table."}) == "/tmp/x/integrations.md")
_ins = [_mod.parse_input(l) for l in ("/tmp/x/a.md: the rules it must follow", "`/tmp/x/a.md` the rules it must follow",
                                      "/tmp/x/a.md:3-9 the rules it must follow")]
expect("an input path followed by a colon or in backticks is read without them",
       [(i["path"], i["why"], i["start"]) for i in _ins] == [
           ("/tmp/x/a.md", "the rules it must follow", None), ("/tmp/x/a.md", "the rules it must follow", None),
           ("/tmp/x/a.md", "the rules it must follow", "3")])

for bad, why in ((OUT.replace("report.md", "report"), "no file extension"),
                 ("/dev/null/nope/report.md", "cannot be made")):
    r = run_seat("compose", brief_file("bad-out.md", GOOD.replace(OUT, bad)), "--role", "reviewer", "--model", "sonnet",
                 "--no-cold-read")
    expect("a deliverable path with %s is refused before dispatch" % why, r.returncode == 1 and why in r.stderr)
r = run_seat("compose", good, "--role", "worker", "--model", "sonnet", "--scope", "~/.claude/scripts/hooks/guard-x.sh",
             "--no-cold-read")
expect("a worker scoped to live hooks is told to edit a scratch copy", "Never edit a live hook file in place" in r.stdout)
r = run_seat("compose", good, "--role", "worker", "--model", "sonnet", "--scope", T, "--no-cold-read")
expect("and a worker scoped elsewhere is not", "live hook" not in r.stdout)

# The receipt table is waiting in the output file before the seat starts.
STUB_OUT = os.path.join(T, "stub-out", "report.md")
stub_brief = brief_file("stub.md", GOOD.replace(OUT, STUB_OUT).replace("## Return", "## Must read\n%s\n%s\n\n## Return" % (GUIDE, TARGET)))
r = run_seat("compose", stub_brief, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
stub_sid = r.stdout.split()[1].rstrip("]")
stub_text = open(STUB_OUT).read() if os.path.exists(STUB_OUT) else ""
expect("compose pre-creates the output with one empty receipt row per source",
       "## Read receipts" in stub_text and "| %s | |" % GUIDE in stub_text and "| %s | |" % TARGET in stub_text)
l = run_seat("land", stub_sid, "--outcome", "ok")
expect("a file still holding only the receipt table is not a finished report",
       l.returncode == 1 and "output file missing" in l.stdout)
KEEP_OUT = os.path.join(T, "keep-out.md")
with open(KEEP_OUT, "w") as f:
    f.write("earlier work\n")
run_seat("compose", brief_file("keep.md", open(stub_brief).read().replace(STUB_OUT, KEEP_OUT)), "--role", "reviewer",
         "--model", "sonnet", "--no-cold-read")
expect("an output file that already exists is left alone", open(KEEP_OUT).read() == "earlier work\n")
hdr = run_seat("header", "--role", "researcher", "--model", "sonnet", "--output", os.path.join(T, "hdr-out.md"),
               "--goal", "g", "--must-read", GUIDE)
expect("seat header --must-read pre-creates the table too", "| %s | |" % GUIDE in open(os.path.join(T, "hdr-out.md")).read())
rec_a = {"must_read": [GUIDE, TARGET], "output": STUB_OUT}
expect("every source is unsigned while its quote cell is empty", _mod.unsigned_receipts(rec_a) == [GUIDE, TARGET])
with open(STUB_OUT, "w") as f:
    f.write(stub_text.replace("| %s | |" % GUIDE, '| %s | "Never skip the smoke test after a release." |' % GUIDE))
expect("a filled row is signed and an empty one is still named", _mod.unsigned_receipts(rec_a) == [TARGET])
with open(STUB_OUT, "w") as f:
    f.write("A report that dropped the table and wrote no receipts.\n")
expect("a report with no table at all leaves every source unsigned", _mod.unsigned_receipts(rec_a) == [GUIDE, TARGET])

# A build brief that names a launched thing must show one run of it.
WGOAL = GOOD.replace("Find every way the relay loop", "Add a new verb to the relay CLI that shows every way the relay loop")
WOUT = os.path.join(T, "worker-out.md")


def worker_seat(text, name="w.md", out=WOUT):
    r = run_seat("compose", brief_file(name, text.replace(OUT, out)), "--role", "worker", "--model", "sonnet",
                 "--scope", T, "--no-cold-read")
    return r, (r.stdout.split()[1].rstrip("]") if r.returncode == 0 else "")


def land_report(sid_, report, out=WOUT):
    with open(out, "w") as f:
        f.write(report)
    return run_seat("land", sid_, "--outcome", "ok")


r, wsid = worker_seat(WGOAL)
expect("a worker brief that names a CLI verb gets the entry-point rule", "Entry-point run" in r.stdout)
l = land_report(wsid, "Built it. All tests pass.\n```\n3 passed\n```\n")
expect("a report with only test output and no entry-point run lands partial",
       l.returncode == 1 and ": partial" in l.stdout and "entry point" in l.stdout)
r, wsid = worker_seat(WGOAL)
l = land_report(wsid, "Entry-point run: relay verb --list\n```\nrelay: 2 rows\n```\n")
expect("a labelled fenced run lands ok", l.returncode == 0 and ": ok" in l.stdout)
r, wsid = worker_seat(WGOAL)
l = land_report(wsid, "UNCONFIRMED: relay verb --list not run\n")
expect("an UNCONFIRMED line lands ok", l.returncode == 0 and ": ok" in l.stdout)
r, wsid = worker_seat(GOOD)
expect("a worker brief naming no entry point gets no entry-point rule", "Entry-point run" not in r.stdout)
expect("landing it needs no captured run", land_report(wsid, "Changed the loop.\n").returncode == 0)
expect("every worker brief carries the one-PR and honest-tests rule",
       "author tests pass, not reviewed" in r.stdout and "under about 800 lines" in r.stdout)
r = run_seat("compose", good, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
expect("a reviewer brief does not get the worker rules", "author tests pass" not in r.stdout)

# One PR per build seat: more than two separate features is refused.
THREE = GOOD.replace("Do: read the code and run probes against a dummy child.",
                     "Do: add the list verb to the relay; add the stop verb to the relay; add the status page to the relay.")
r, _ = worker_seat(THREE, "three.md")
expect("a worker brief listing three features is refused", r.returncode == 1 and "one PR per build seat" in r.stderr)
expect("the refusal is logged", "separate features" in open(os.path.join(T, "seats", "refusals.jsonl")).read())
BULLETS = GOOD.replace("Do: read the code and run probes against a dummy child.",
                       "Do:\n- add the list verb to the relay\n- add the stop verb to the relay\n  with a confirm prompt first\n- add the status page")
r, _ = worker_seat(BULLETS, "bullets.md")
expect("bulleted features are counted, and a wrapped line belongs to the bullet above it", r.returncode == 1)
TWO = GOOD.replace("Do: read the code and run probes against a dummy child.",
                   "Do: add the list verb to the relay; add the stop verb to the relay.")
r, _ = worker_seat(TWO, "two.md")
expect("two features compose", r.returncode == 0)
r = run_seat("compose", brief_file("three-r.md", THREE), "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
expect("a reviewer brief is not held to the feature limit", r.returncode == 0)
# Review fixes: each pins one way a seat could skip a receipt or a proof.
RACE_OUT = os.path.join(T, "race-out.md")
with open(RACE_OUT, "w") as f:
    f.write("finished report\n")
_real_exists = os.path.exists
os.path.exists = lambda p_, _r=_real_exists: False if p_ == RACE_OUT else _r(p_)   # the report lands after the check
try:
    race_stub = _mod.precreate_receipts(RACE_OUT, [GUIDE])
finally:
    os.path.exists = _real_exists
expect("a report that appears after the existence check is not truncated by the stub",
       race_stub is None and open(RACE_OUT).read() == "finished report\n")

URL = "https://example.com/guide"
ubrief = brief_file("url.md", GOOD.replace("## Return", "## Must read\n%s\n\n## Return" % URL))
r = run_seat("compose", ubrief, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
usid = r.stdout.split()[1].rstrip("]")
with open(ROUT, "w") as f:
    f.write("## Read receipts\n\n| source | quoted line |\n|---|---|\n| %s | |\n# Findings\nThe loop exits cleanly on every path.\n" % URL)
l = run_seat("land", usid, "--outcome", "ok")
expect("a URL row with a blank quote cell does not satisfy landing, even with a report under it",
       l.returncode == 1 and "empty quote cell" in l.stdout)
with open(ROUT, "w") as f:
    f.write("| %s | the page says to run the migration first |\n" % URL)
expect("a URL row with something in the quote cell lands ok", run_seat("land", usid, "--outcome", "ok").returncode == 0)

GITSRC = "git show HEAD:guide.md"
GIT_OUT = os.path.join(T, "git-out.md")
rec_g = {"must_read": [GITSRC], "output": GIT_OUT}
with open(GIT_OUT, "w") as f:
    f.write("| %s | |\n" % GITSRC)
expect("a git show row with an empty quote cell is still unsigned", _mod.unsigned_receipts(rec_g) == [GITSRC])
with open(GIT_OUT, "w") as f:
    f.write('| %s | "Never skip the smoke test after a release." |\n' % GITSRC)
expect("a git show row with a quote is signed", _mod.unsigned_receipts(rec_g) == [])

r, wsid = worker_seat(WGOAL)
l = land_report(wsid, "Built it.\nUNCONFIRMED: Windows build not run\n")
expect("an UNCONFIRMED line about something else does not stand in for the entry-point run",
       l.returncode == 1 and ": partial" in l.stdout and "entry point" in l.stdout)

ONE = GOOD.replace("Do: read the code and run probes against a dummy child.",
                   "Do: add the export command to the relay; write regression tests for it; update the documentation for it.")
r, _ = worker_seat(ONE, "one-export.md")
expect("tests and docs for one feature are not separate features", r.returncode == 0)
# Round 2.
# A longer URL on the same host is not a receipt for the shorter one it starts with.
U1, U2 = "https://example.com/guide", "https://example.com/guide/advanced"
u2brief = brief_file("urls.md", GOOD.replace("## Return", "## Must read\n%s\n%s\n\n## Return" % (U1, U2)))
r = run_seat("compose", u2brief, "--role", "reviewer", "--model", "sonnet", "--no-cold-read")
u2sid = r.stdout.split()[1].rstrip("]")
with open(ROUT, "w") as f:
    f.write("| source | quoted line |\n|---|---|\n| %s | |\n| %s | the advanced page lists every flag |\n" % (U1, U2))
l = run_seat("land", u2sid, "--outcome", "ok")
expect("filling only the longer URL's row leaves the shorter URL unreceipted",
       l.returncode == 1 and U1 + ": receipt row has an empty quote cell" in l.stdout)
with open(ROUT, "w") as f:
    f.write("| %s/ | the guide opens with install steps |\n| %s | the advanced page lists every flag |\n" % (U1, U2))
expect("a trailing slash on the URL still matches its row", run_seat("land", u2sid, "--outcome", "ok").returncode == 0)

# A record composed before entry words were stored keeps accepting any UNCONFIRMED line.
r, wsid = worker_seat(WGOAL)
rec_path = os.path.join(T, "seats", wsid + ".json")
rec_json = json.load(open(rec_path))
del rec_json["entry_terms"]
json.dump(rec_json, open(rec_path, "w"))
l = land_report(wsid, "UNCONFIRMED: /usr/local/bin/import-data not run\n")
expect("an older record accepts a path-only UNCONFIRMED line", l.returncode == 0 and ": ok" in l.stdout)

# What the brief says not to touch is not an entry point the seat must run.
KEEPOUT = WGOAL.replace("Do not: edit the file under review.", "Do not: edit the legacy dashboard.")
r, wsid = worker_seat(KEEPOUT, "keepout.md")
l = land_report(wsid, "UNCONFIRMED: legacy dashboard rendering not run\n")
expect("an entry point named only on the Do not line does not satisfy the proof",
       l.returncode == 1 and ": partial" in l.stdout and "entry point" in l.stdout)
r, _ = worker_seat(GOOD.replace("Do not: edit the file under review.", "Do not: edit the legacy dashboard page."), "keepout2.md")
expect("an entry word only on the Do not line adds no entry-point rule", "Entry-point run" not in r.stdout)

# A feature with a doc word in it still counts as a feature.
DOCSEARCH = GOOD.replace("Do: read the code and run probes against a dummy child.",
                         "Do: add CSV export to the relay; add row filters to the relay; add documentation search to the relay.")
r, _ = worker_seat(DOCSEARCH, "docsearch.md")
expect("documentation search is a feature, not documentation for another one",
       r.returncode == 1 and "one PR per build seat" in r.stderr)

# The setup card: shown when cheap, asked with a default when dear, and held for a yes when a rule says ask.
def setup(*args):
    r = run_seat("setup", "check the relay", *args)
    sids = sorted(os.listdir(os.path.join(T, "seats", "setups")), key=lambda n: os.path.getmtime(os.path.join(T, "seats", "setups", n))) \
        if os.path.isdir(os.path.join(T, "seats", "setups")) else []
    return r, (sids[-1][:-5] if sids else "")


CHEAP = ["--row", "find|sonnet|high|2|reads each half"]
DEAR = ["--row", "find|sonnet|high|4|reads each quarter", "--row", "judge|opus|high|1|rules on what is left"]
LESS = ["--cheaper", "find|sonnet|high|2|reads each half", "--loses", "one reader per half, so less overlap"]
r, sid = setup(*CHEAP)
expect("a cheap setup is shown and starts", "about $7. Starting now." in r.stdout and "Reply" not in r.stdout)
r, sid = setup(*DEAR, *LESS, "--wait", "0.01")
expect("a dear setup asks, names the cheaper one and says what happens with no reply",
       "about $24" in r.stdout and "CHEAPER, about $7" in r.stdout and "No reply by" in r.stdout and "I start it as shown" in r.stdout)
w = run_seat("setup-wait", sid)
expect("with no reply the wait ends on the default", w.stdout.strip() == sid + ": go")
r, sid = setup(*DEAR, *LESS, "--wait", "60")
run_seat("setup-answer", sid, "cheaper")
expect("the owner's word beats the default", run_seat("setup-wait", sid).stdout.strip() == sid + ": cheaper")
BIG = ["--row", "build|fable|high|4|one area each"]
r, sid = setup(*BIG)
expect("past $50 with no cheaper version the default is to leave it", "I leave it and do other work" in r.stdout)
expect("past $50 the full setup cannot be the default", setup(*BIG, "--default", "go")[0].returncode == 1)
r, sid = setup(*CHEAP, "--must-ask", "you asked to see this one first")
expect("a setup a rule says to ask about waits for a yes", "waits for your yes" in r.stdout and "No reply by" not in r.stdout)
expect("and it never times out into a go", run_seat("setup-wait", sid).returncode == 1)
r, sid = setup("--row", "judge|opus|xhigh|1|the hard call")
expect("extra-high effort asks by itself", "extra-high effort" in r.stdout and "waits for your yes" in r.stdout)
r, sid = setup(*BIG, "--cheaper", "judge|opus|xhigh|1|the hard call")
expect("extra-high effort in the cheaper version waits for a yes too", "waits for your yes" in r.stdout and "No reply by" not in r.stdout)
for bad in ("find|sonnet|high|2", "find|mystery|high|2|why", "find|sonnet|high|0|why"):
    expect("a row the owner could not judge is refused: " + bad, setup("--row", bad)[0].returncode == 1)
finish()

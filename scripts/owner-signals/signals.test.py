"""Checks the owner-signals engine and its signal table.

Run: python3 ~/.claude/scripts/owner-signals/signals.test.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

ENGINE = os.path.join(HERE, "signals.py")
HINTER = os.path.expanduser("~/.claude/hinters/39-owner-signals.sh")
T = tempfile.mkdtemp(prefix="owner-signals-test-")
ENV = dict(os.environ, OWNER_SIGNALS_STATE=os.path.join(T, "state"), OWNER_SIGNALS_LOG=os.path.join(T, "log.jsonl"))
ENV.pop("CLAUDE_CODE_SESSION_ID", None)


def run(args, text="", sid=""):
    env = dict(ENV, CLAUDE_HINT_SID=sid)
    return subprocess.run([sys.executable, ENGINE] + args, input=text, capture_output=True, text=True, env=env).stdout.strip()


def heard(text):
    return run(["check", text]).split()


# The owner's own words, 8 to 22 December, and ordinary prompts that share their words.
FOUR = "Some feedback:\n- the chips are cramped\n- the header jumps\n- wrong icon on Send\n- no tooltip on the date"
for want, words in (("feedback-list", FOUR),
                    ("feedback-list", "1. done\n2. yes\n3. the picker is still slow\n4. go on"),
                    ("feedback-list", "[Image #1] [Image #2] [Image #3] these are all off"),
                    ("feedback-list", "you really ignored my callout last night on this UI needing improvement"),
                    ("status-ask", "What all is done and left, give me meaningful updates instead of numbers"),
                    ("status-ask", "Status update please"),
                    ("status-ask", "Show me your full task list from here on as a table"),
                    ("status-ask", "tell me what do you need from me when you are done"),
                    ("away-said", "I gotta go to sleep, don't get blocked on cloudflare grant if I'm not here"),
                    ("away-said", "going to bed now, check with others and get started :D"),
                    ("on-phone", "TUI wizard for all questions please, I'm on my phone"),
                    ("on-phone", "/catchup at x.md, I am gonna go away and only have access via claude mobile")):
    expect("%s hears: %s" % (want, words[:44].replace("\n", " ")), want in heard(words))
for words in ("fix it", "- one\n- two\n- three", "improve the performance of the export query", "what is lacking in the docs index?",
              "the process went to sleep and never woke", "The app on my phone crashed", "/away done", "check the http status in the report",
              "<pasted_content id=1>\n- a\n- b\n- c\n- d\n</pasted_content id=1> what is this?",
              "```\n1. a\n2. b\n3. c\n4. d\n```\nwhy does this print twice?"):
    expect("quiet on: %s" % words[:44].replace("\n", " "), heard(words) == ["none"])

# Saving something in the gcc: say where it goes and which index lists it. A question about the gcc is not a save.
for words in ("note this in gcc", "rule for this project + rule in gcc", "put it in the gcc animation guide as well",
              "ensure both tools are documented in gcc before that", "also update gcc with references to these tools"):
    expect("a save is heard: %s" % words[:40], run(["check", words]) == "save-in-gcc")
for words in ("commit and push gcc", "how is this documented in gcc?", "check the ui guidance in gcc", "add it to the gcc proposal",
              "did you use the updated title guidance in gcc", "note it in gcc-work", "/gcc-proposal write it in gcc"):
    expect("not a save: %s" % words[:40], run(["check", words]) == "none")
save = run(["match"], "note this in gcc", sid="sess-save")
expect("the save line names the placement guide and the index", "PLACEMENT.md" in save and "LOOKUP.md" in save)
expect("and is said once a session", run(["match"], "note that in gcc too", sid="sess-save") == "")

expect("the table lints clean", run(["lint"]) .startswith("ok"))

# Firing: a hint, a log row, a per-session cap, and nothing without a session.
hint = run(["match"], FOUR, sid="sess-a")
expect("a match prints the hint naming its record", "own task" in hint and hint.startswith("[owner-signal]"))
rows = [json.loads(l) for l in open(ENV["OWNER_SIGNALS_LOG"])]
expect("and logs which signal fired", rows[-1]["signal"] == "feedback-list" and rows[-1]["sid"] == "sess-a")
for _ in range(5):
    run(["match"], FOUR, sid="sess-a")
expect("it stops at the per-session cap", run(["match"], FOUR, sid="sess-a") == "")
expect("another session starts its own count", run(["match"], FOUR, sid="sess-b") != "")
expect("a quiet prompt prints nothing", run(["match"], "ship it", sid="sess-c") == "")

# A broken table never breaks the owner's prompt.
bad = os.path.join(T, "bad.json")
open(bad, "w").write("{ not json")
out = subprocess.run([sys.executable, ENGINE, "match"], input=FOUR, capture_output=True, text=True,
                     env=dict(ENV, OWNER_SIGNALS_FILE=bad, CLAUDE_HINT_SID="s"))
expect("a broken table prints nothing and exits 0", out.returncode == 0 and out.stdout == "")

# The hinter is wired into the pipeline: executable, and it hands the prompt over.
expect("the hinter is executable", os.access(HINTER, os.X_OK))
via = subprocess.run(["bash", HINTER], input=FOUR, capture_output=True, text=True,
                     env=dict(ENV, CLAUDE_HINT_SID="sess-hinter")).stdout
expect("the hinter passes the prompt to the engine", "[owner-signal]" in via)
finish()

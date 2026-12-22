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


def fires(text):
    return run(["check", text]) == "concern-to-callout"


# The owner's words from the winhere-pim incident (callouts.jsonl, 4 Dec) and the night before.
for words in ("The load sheet configuration screen is so messy and overwhelimg wow",
              "you really ignored my callout last night on this UI needing improvement",
              "The new load sheet page is so lacking, why don't rotors and pads have a standard icon",
              "this setup UI needs improvement",
              "the dashboard feels unfinished"):
    expect("fires on the owner's concern: %s" % words[:40], fires(words))

# Ordinary asks that must stay quiet.
for words in ("improve the performance of the export query",
              "what is lacking in the docs index?",
              "the logs are messy to grep, use rg",
              "/callouts add the setup screen is messy",
              "fix it"):
    expect("quiet on: %s" % words[:40], not fires(words))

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
hint = run(["match"], "this page is so cluttered", sid="sess-a")
expect("a match prints the hint naming /callouts", "/callouts" in hint and hint.startswith("[owner-signal]"))
rows = [json.loads(l) for l in open(ENV["OWNER_SIGNALS_LOG"])]
expect("and logs which signal fired", rows[-1]["signal"] == "concern-to-callout" and rows[-1]["sid"] == "sess-a")
for _ in range(2):
    run(["match"], "still so cluttered", sid="sess-a")
expect("it stops at the per-session cap", run(["match"], "so cluttered again", sid="sess-a") == "")
expect("another session starts its own count", run(["match"], "so cluttered", sid="sess-b") != "")
expect("a quiet prompt prints nothing", run(["match"], "ship it", sid="sess-c") == "")

# A broken table never breaks the owner's prompt.
bad = os.path.join(T, "bad.json")
open(bad, "w").write("{ not json")
out = subprocess.run([sys.executable, ENGINE, "match"], input="so messy", capture_output=True, text=True,
                     env=dict(ENV, OWNER_SIGNALS_FILE=bad, CLAUDE_HINT_SID="s"))
expect("a broken table prints nothing and exits 0", out.returncode == 0 and out.stdout == "")

# The hinter is wired into the pipeline: executable, and it hands the prompt over.
expect("the hinter is executable", os.access(HINTER, os.X_OK))
via = subprocess.run(["bash", HINTER], input="this screen is so overwhelming", capture_output=True, text=True,
                     env=dict(ENV, CLAUDE_HINT_SID="sess-hinter")).stdout
expect("the hinter passes the prompt to the engine", "[owner-signal]" in via)
finish()

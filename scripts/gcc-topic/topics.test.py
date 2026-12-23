"""Checks the gcc-topic engine, its table and its hinter.

Run: python3 ~/.claude/scripts/gcc-topic/topics.test.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

ENGINE = os.path.join(HERE, "topics.py")
HINTER = os.path.expanduser("~/.claude/hinters/42-gcc-topic.sh")
T = tempfile.mkdtemp(prefix="gcc-topic-test-")
ENV = dict(os.environ, GCC_TOPIC_STATE=os.path.join(T, "state"), GCC_TOPIC_LOG=os.path.join(T, "log.jsonl"))
ENV.pop("CLAUDE_CODE_SESSION_ID", None)


def run(args, text="", sid="", **env):
    return subprocess.run([sys.executable, ENGINE] + args, input=text, capture_output=True, text=True,
                          env=dict(ENV, CLAUDE_HINT_SID=sid, **env))


def topics(text):
    return run(["check", text]).stdout.split()


def table(change):
    """A copy of the real table with one change made to it."""
    data = json.load(open(os.path.join(HERE, "topics.json")))
    change(data["topics"])
    f = os.path.join(T, "table.json")
    json.dump(data, open(f, "w"))
    return f


# Asks in the shapes the owner types, typos included.
for text, want in (("add a cache clear command, gcc cli best practices", ["cli"]),
                   ("see how gcc tui confirmation works", ["tui"]),
                   ("did you write the pr title as per gcc guidance?", ["pr"]),
                   ("check gcc for ideateon variants", ["variants"]),
                   ("consult gcc best practies and see what animationss fit", ["motion"]),
                   ("feel free to read the gcc guidance on mac apps", ["mac"]),
                   ("cli tool + html dashboard + gcc best practices for both cli tool and html dashboard", ["cli", "page"]),
                   ("gcc::tui please", ["tui"]),
                   ("rewrite this readme, follow the gcc writing guidelines", ["writing"]),
                   ("the gemini models can audit it. first read up on them in gcc", ["models"]),
                   ("add a --json flag to the gcc cli, follow best practices", ["cli"]),
                   ("what does the gcc say about cli help text?", ["cli"]),
                   ("do we have anything in gcc for animations?", ["motion"]),
                   ("you didn't follow gcc best practices for a repo, does it go under gcc::git-repo?", ["repo"]),
                   ("set up the new repo as per gcc guidance", ["repo"])):
    expect("hears %s in: %s" % ("+".join(want), text[:44]), topics(text) == want)

for text in ("commit and push gcc once done", "gcc-gh status 12, then use the cli", "for the gcc gh guidance, fix the cli",
             "/gcc-proposal check the cli rules", "check how other systems in gcc do this", "std::vector rules for the ui",
             "read the gcc docs and rules before writing anything", "dont use gcc guidance for this html mock",
             "brew says use gcc 14, the cli will not build",
             "gcc::rules", "follow the cli best practices", "compile the cli using gcc", "write down the cli rules in gcc",
             "<pasted_content id=1>follow gcc cli best practices</pasted_content id=1> what is this?",
             "follow gcc cli best practices " + "log line " * 500):
    expect("quiet on: %s" % text[:48], topics(text) == ["none"])

# One hint per topic per session, five lines at most.
first = run(["match"], "gcc cli best practices", sid="a").stdout
expect("the row names a guide, a part and a check", all(w in first for w in ("cli-tui-standard.md", "scripts/tui/", "smoke.sh")))
expect("a second ask in the session is quiet", run(["match"], "gcc cli best practices", sid="a").stdout == "")
both = run(["match"], "gcc guidance for the cli, the html page and the ui", sid="a").stdout
expect("a later ask brings only the new topics", "gcc::page" in both and "gcc::ui" in both and "gcc::cli" not in both)
expect("another session starts fresh", run(["match"], "gcc cli best practices", sid="b").stdout == first)
expect("every hint fits five lines", all(len(run(["match"], t).stdout.splitlines()) <= 5
                                          for t in ("gcc cli guide", "gcc guide: cli, html, ui, gemini, animation")))

# Asked by name, and the table's own check.
expect("a topic answers to its other names", run(["terminal"]).stdout == run(["gcc::cli"]).stdout != "")
expect("an unknown topic exits 2 and lists the real ones", (lambda r: r.returncode == 2 and "cli" in r.stderr)(run(["nope"])))
expect("the table lints clean", run(["lint"]).returncode == 0)
link = os.path.join(T, "gcc-topic")
os.symlink(os.path.join(HERE, "topics.py"), link)
expect("it finds its table when run through a link", subprocess.run([sys.executable, link, "lint"], capture_output=True).returncode == 0)
broken = run(["lint"], GCC_TOPIC_FILE=table(lambda t: t[0]["read"][0].update(path="conventions/gone.md")))
expect("a guide that moved fails the lint", broken.returncode == 1 and "gone.md" in broken.stdout)
expect("a row with no checks fails the lint", run(["lint"], GCC_TOPIC_FILE=table(lambda t: t[1].pop("check"))).returncode == 1)

# Nothing wrong with the table reaches the owner's prompt.
half = table(lambda t: t[0].pop("hears"))
expect("a malformed row is skipped and the others still answer", "gcc::page" in run(["match"], "gcc html and cli guide", GCC_TOPIC_FILE=half).stdout)
bad = os.path.join(T, "bad.json")
for content in ("{ not json", "", "{}", '{"topics": []}', '{"topics": [null]}'):
    open(bad, "w").write(content)
    r = run(["match"], "gcc cli best practices", GCC_TOPIC_FILE=bad)
    expect("a table of %r prints nothing and exits 0" % content, (r.returncode, r.stdout, r.stderr) == (0, "", ""))
expect("an empty prompt prints nothing", run(["match"], "").stdout == "")

# The hinter is wired in: executable, and it hands the prompt over.
expect("the hinter is executable", os.access(HINTER, os.X_OK))
via = subprocess.run(["bash", HINTER], input="GCC cli best practices", capture_output=True, text=True, env=dict(ENV, CLAUDE_HINT_SID="h")).stdout
expect("the hinter passes the prompt to the engine", via.startswith("gcc::cli"))
finish()

"""Checks the port ledger's project blocks: one block per project, one port per role, for good.

Runs against a scratch home with its own ledger and throwaway repositories, so nothing here
reads or writes the real one.

Run: python3 ~/.claude/scripts/dev-servers/ports.test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

PORTS = os.environ.get("PORTS_UNDER_TEST", os.path.join(HERE, "ports.sh"))
T = os.path.realpath(tempfile.mkdtemp())
ENV = dict(os.environ, HOME=T, GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
LEDGER = os.path.join(T, ".claude", "dev-servers", "port-events.jsonl")


def ports(*args):
    return subprocess.run(["bash", PORTS, *map(str, args)], capture_output=True, text=True, env=ENV, cwd=T)


def port(*args):
    out = ports(*args).stdout.strip()
    return int(out) if out.isdigit() else out


def git(d, *args):
    subprocess.run(["git", "-C", d, *args], capture_output=True, env=ENV, check=True)


def repo(name):
    d = os.path.join(T, name)
    os.makedirs(d)
    git(d, "init", "-q")
    git(d, "commit", "-q", "--allow-empty", "-m", "x")
    return d


def serve(number, cwd):
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(number), "--bind", "127.0.0.1"], cwd=cwd,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return p


a, b = repo("alpha"), repo("beta")
wt = os.path.join(T, "alpha-topic")
git(a, "worktree", "add", "-q", "-b", "topic", wt)

web = port("claim", "--role", "web", "--cwd", a)
base = web - web % 10
expect("a project's first role gets the first port of its block", isinstance(web, int) and web == base and 7100 <= web < 8000)
expect("asking again gives the same port", port("claim", "--role", "web", "--cwd", a) == web)
expect("so does a worktree of the same project", port("claim", "--role", "web", "--cwd", wt) == web)
api = port("claim", "--role", "api", "--cwd", wt)
expect("another role gets the next port of the same block", api == web + 1)
other = port("claim", "--role", "web", "--cwd", b)
expect("another project gets a block of its own", other - other % 10 != base)
expect("block prints it, and does not assign a second one", port("block", "--cwd", a) == base == port("block", "--cwd", wt))

expect("the project may launch on its own port, from any worktree", ports("check", web, wt).stdout.strip() == "OK claimed-owner")
expect("another project may not", ports("check", web, b).stdout.startswith("CLAIMED"))
expect("nor on a free port inside that block", ports("check", base + 4, b).stdout.startswith("CLAIMED alpha's block"))
expect("the project itself may", ports("check", base + 4, a).stdout.strip() == "OK")

shot = port("claim", "--preview", "mock", "--cwd", a)
expect("a preview takes the block's last four", shot == base + 6)
expect("the same preview keeps its port", port("claim", "--preview", "mock", "--cwd", wt) == shot)
more = [port("claim", "--preview", "m%d" % i, "--cwd", a) for i in range(3)]
expect("three more fill them", more == [base + 7, base + 8, base + 9])
spill = ports("claim", "--preview", "m9", "--cwd", a)
expect("a fifth comes from the shared band and says so", 6200 <= int(spill.stdout) < 6500 and "shared band" in spill.stderr)
rows = [json.loads(line) for line in open(LEDGER)]
for r in rows:
    if r.get("role") == "preview:mock":
        r["ts"] = "2020-01-01T00:00:00Z"
open(LEDGER, "w").write("".join(json.dumps(r) + "\n" for r in rows))
expect("an expired preview's port is used again", port("claim", "--preview", "later", "--cwd", a) == shot)

# A second worktree running the same role at the same time cannot have the same port.
p = serve(web, a)
try:
    r = ports("claim", "--role", "web", "--cwd", wt)
    expect("a role already up from another worktree gives this one a preview port",
           int(r.stdout) != web and "already serving" in r.stderr)
    r = ports("claim", "--role", "web", "--cwd", a)
    expect("asked from the same worktree it is still the role's port", int(r.stdout) == web and "already in use" in r.stderr)
    seen = json.loads(ports("projects", "--json").stdout)
    alpha = next(x for x in seen["projects"] if x["project"] == "alpha")
    expect("projects shows what is running", [x["running"] for x in alpha["ports"] if x["name"] == "web"] == [True])
finally:
    p.kill()
    p.wait()
expect("after the server stops the role has not moved", port("claim", "--role", "web", "--cwd", a) == web)

for role in ("db", "docs", "admin", "jobs"):
    ports("claim", "--role", role, "--cwd", a)
full = ports("claim", "--role", "seventh", "--cwd", a)
expect("a seventh role is refused and names who holds the six", full.returncode == 1 and "web %d" % web in full.stderr
       and "jobs %d" % (base + 5) in full.stderr)
ports("free", base + 4)
expect("freeing one makes room", port("claim", "--role", "seventh", "--cwd", a) == base + 4)

out = ports("claim", "--role", "web", "--cwd", T)
expect("a folder with no repository has no block, and is told what to use", out.returncode == 2 and "--tier 3" in out.stderr)
expect("the older claims still work", 6200 <= port("claim", "thing", "--tier", 3) < 6500 and 5100 <= port("claim", "svc", "--tier", 2) < 5400)

# Many projects asking at once: no two may be given the same block.
many = [repo("p%d" % i) for i in range(6)]
with ThreadPoolExecutor(6) as pool:
    got = list(pool.map(lambda d: port("claim", "--role", "web", "--cwd", d), many))
expect("six projects asking at once get six blocks", len({g - g % 10 for g in got if isinstance(g, int)}) == 6)

ports("block", "--cwd", b, "--release")
expect("a block is given up only by hand, and its ports go with it", "beta" not in ports("projects").stdout
       and ports("check", other, a).stdout.strip() == "OK")
expect("the rest of a released ledger still reads", "alpha" in ports("projects").stdout and ports("scan").returncode == 0)

finish()

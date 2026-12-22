#!/usr/bin/env python3
"""Runs zusage as a subprocess against a throwaway Claude folder with two small
transcripts, so the real transcripts, cache and report page are never touched.

Run: /usr/bin/python3 ~/.claude/scripts/usage-flame/test_usage_flame.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "usage-flame.py")
PY = "/usr/bin/python3"
results = []


def expect(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not detail else "\n     got: " + str(detail)))


T = tempfile.mkdtemp(prefix="zusage-test-")
ROOT = os.path.join(T, "claude")
os.makedirs(os.path.join(ROOT, "projects", "proj-a"))
os.makedirs(os.path.join(ROOT, "scripts"))
os.symlink(os.path.join(os.path.dirname(HERE), "pages"), os.path.join(ROOT, "scripts", "pages"))
CACHE = os.path.join(T, "cache", "requests.json")
OUT = os.path.join(T, "out", "index.html")


def transcript(name, mid, out_tokens):
    ts = datetime.fromtimestamp(time.time() - 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    rec = {"timestamp": ts, "cwd": "/tmp/proj-a", "sessionId": "abcdef123456", "entrypoint": "cli",
           "message": {"id": mid, "model": "claude-opus-4-5",
                       "usage": {"input_tokens": 10, "output_tokens": out_tokens, "cache_read_input_tokens": 0,
                                 "cache_creation_input_tokens": 0}}}
    path = os.path.join(ROOT, "projects", "proj-a", name)
    with open(path, "w") as f:
        f.write(json.dumps(rec) + "\n")
    return path


good = transcript("one.jsonl", "msg_1", 50)


def run(*args, root=ROOT):
    env = {**os.environ, "CLAUDE_CONFIG_DIR": root, "ZUSAGE_CACHE": CACHE}
    return subprocess.run([PY, TOOL, "--no-open", "--out", OUT, *args], capture_output=True, text=True, env=env)


try:
    r = run()
    lines = r.stdout.strip().splitlines()
    expect("a normal run prints one stdout line, the page path, and notes go to stderr",
           r.returncode == 0 and len(lines) == 1 and lines[0].startswith(OUT) and "transcripts" in r.stderr, r.stdout + r.stderr)
    page = open(OUT).read() if os.path.exists(OUT) else ""
    expect("the page holds the request", '"rows"' in page and "claude-opus-4-5" in page)
    leftovers = [n for d in (os.path.dirname(OUT), os.path.dirname(CACHE)) for n in os.listdir(d) if n.endswith(".tmp")]
    expect("no temp file is left after the page and the cache are written whole", not leftovers, leftovers)

    # a damaged cache is rebuilt, and the new one is valid JSON
    with open(CACHE, "w") as f:
        f.write('{"v": 1, "files": {"x": ')
    r = run()
    ok = r.returncode == 0
    try:
        json.load(open(CACHE))
    except ValueError:
        ok = False
    expect("a truncated cache is read as empty and rewritten valid", ok, r.stderr)

    # the window must be a real number of days
    for days in ("0", "-3", "abc"):
        r = run("--days", days)
        expect("--days %s: exit 2, a sentence, no traceback" % days, r.returncode == 2 and "Traceback" not in r.stderr, r.stderr)

    # one unreadable transcript does not kill the run
    bad = transcript("two.jsonl", "msg_2", 70)
    os.chmod(bad, 0)
    try:
        r = run("--rebuild")
        expect("an unreadable transcript is skipped with a warning (exit 0)",
               r.returncode == 0 and "Traceback" not in r.stderr and "skipped" in r.stderr, r.stderr)
    finally:
        os.chmod(bad, 0o644)

    # --out that cannot be written is a sentence, exit 1
    os.makedirs(os.path.join(T, "adir"))
    env = {**os.environ, "CLAUDE_CONFIG_DIR": ROOT, "ZUSAGE_CACHE": CACHE}
    r = subprocess.run([PY, TOOL, "--no-open", "--out", os.path.join(T, "adir")], capture_output=True, text=True, env=env)
    expect("--out on a folder: exit 1, a sentence, no traceback", r.returncode == 1 and "Traceback" not in r.stderr and "zusage: cannot write" in r.stderr and ".tmp" not in r.stderr, r.stderr)

    r = run(root=os.path.join(T, "no-claude-here"))
    expect("a missing transcripts folder: exit 1, says so, writes nothing new", r.returncode == 1 and "no transcripts folder" in r.stderr, r.stderr)
    out = subprocess.run([PY, TOOL, "--help"], capture_output=True, text=True).stdout
    expect("--help has an EXAMPLES block", "\nEXAMPLES\n  zusage" in out, out)

    # the page kit missing is a sentence
    bare = os.path.join(T, "bare")
    os.makedirs(os.path.join(bare, "projects"))
    r = run(root=bare)
    expect("a missing page kit: exit 1, a sentence, no traceback", r.returncode == 1 and "page kit" in r.stderr and "Traceback" not in r.stderr, r.stderr)
finally:
    shutil.rmtree(T, ignore_errors=True)

print("\n%d/%d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)

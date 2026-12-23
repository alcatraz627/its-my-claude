#!/usr/bin/env python3
"""Checks bash-front.py against real commands: a guard it would leave out must have had nothing to say.

  bash-front-replay.py gather OUT [--since 2026-11-23] [--until 2026-12-23]
        reads the transcripts once and writes the shell commands to run: every one that any guard spoke
        about, and a random sample of the rest
  bash-front-replay.py run OUT [--quiet-sample 3000] [--workers 8] [--guard NAME] [--part 1/3]
        starts, for each command, every guard the front would leave out, and lists the ones that spoke

Three guards are not started here because they change real state or call GitHub and Google: gcc-gh, the
cloud login check and the learned notes. The front asks those the same question they ask themselves.
Session names are made up and the ledger is a temporary file, so nothing real is marked as seen.
"""
import argparse
import concurrent.futures as cf
import glob
import importlib.util
import json
import os
import random
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("bash_front", os.path.join(HERE, "bash-front.py"))
front = importlib.util.module_from_spec(spec)
spec.loader.exec_module(front)
LEFT_OUT = re.compile(r"gcc-gh hook|gcloud-auth-hook|subconscious/hooks/pre-tool-use")


def one_file(job):
    """(commands by call id, ids some hook spoke about) from one transcript."""
    path, since, until = job
    calls, spoke = {}, set()
    with open(path, errors="replace") as f:
        for line in f:
            is_call, is_hook = '"name":"Bash"' in line, '"PreToolUse"' in line and '"attachment"' in line
            is_error = '"is_error":true' in line     # a refusal comes back as the call's own failed result
            if not (is_call or is_hook or is_error):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not since <= (row.get("timestamp") or "") < until:
                continue
            at = row.get("attachment") or {}
            if is_hook and at.get("hookEvent") == "PreToolUse" and at.get("toolUseID"):
                said = at.get("type") != "hook_success" or str(at.get("stdout") or at.get("content") or "").strip()
                if said and str(at.get("stdout") or "").strip() != "{}":
                    spoke.add(at["toolUseID"])
            parts = (row.get("message") or {}).get("content") if is_error else None
            for part in parts if isinstance(parts, list) else []:
                if isinstance(part, dict) and part.get("is_error") and not str(part.get("content")).lstrip("[{'\"").startswith("Exit code"):
                    spoke.add(part.get("tool_use_id"))
            for part in (row.get("message") or {}).get("content") or [] if is_call else []:
                if isinstance(part, dict) and part.get("name") == "Bash" and isinstance((part.get("input") or {}).get("command"), str):
                    calls[part["id"]] = (part["input"]["command"], row.get("cwd") or "/")
    return calls, spoke


def gather(a):
    files = [f for pat in ("*/*.jsonl", "*/*/subagents/*.jsonl") for f in glob.glob(os.path.expanduser("~/.claude/projects/") + pat)
             if os.path.getmtime(f) > __import__("datetime").datetime.fromisoformat(a.since).timestamp()]
    calls, spoke = {}, set()
    with cf.ProcessPoolExecutor(a.workers) as pool:
        for c, s in pool.map(one_file, [(f, a.since, a.until) for f in files], chunksize=4):
            calls.update(c)
            spoke |= s
    loud, quiet = set(), set()
    for i, c in calls.items():
        (loud if i in spoke else quiet).add(c)
    with open(a.out, "w") as f:
        for kind, rows in (("spoke", loud), ("quiet", quiet - loud)):
            for cmd, cwd in sorted(rows):
                f.write(json.dumps({"kind": kind, "cmd": cmd, "cwd": cwd}) + "\n")
    print("%d files, %d commands: %d different ones a guard spoke about, %d different ones none did" % (len(files), len(calls), len(loud), len(quiet - loud)))


def left_out(job):
    n, row, guard, env = job
    inp = {"session_id": "front-replay-%d" % n, "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": row["cwd"], "tool_input": {"command": row["cmd"]}}
    picked = {g["run"] for g in front.chosen(ROWS, inp)}
    raw, spoke = json.dumps(inp).encode(), []
    cwd = row["cwd"] if os.path.isdir(row["cwd"]) else "/"
    tried = 0
    for g in ROWS:
        if g["run"] in picked or LEFT_OUT.search(g["run"]) or (guard and guard not in g["run"]):
            continue
        tried += 1
        p = subprocess.run(["/bin/sh", "-c", g["run"]], input=raw, capture_output=True, env=env, cwd=cwd, timeout=120)
        if p.returncode == 2 or p.stdout.strip() not in (b"", b"{}"):
            spoke.append((g["run"].split("/")[-1], (p.stdout or p.stderr).decode(errors="replace")[:160]))
    return row["cmd"], spoke, len(picked), tried


def run(a):
    rows = [json.loads(line) for line in open(a.out)]
    quiet = [r for r in rows if r["kind"] == "quiet"]
    rows = [r for r in rows if r["kind"] == "spoke"] + random.Random(23).sample(quiet, min(a.quiet_sample, len(quiet)))
    if a.part:
        k, n = map(int, a.part.split("/"))
        rows = rows[k - 1::n]
    env = {**os.environ, "HOOK_TEST": "1", "WARN_LOG_STORE": os.path.join(tempfile.mkdtemp(), "warn.jsonl")}
    missed = started = tried = 0
    with cf.ThreadPoolExecutor(a.workers) as pool:
        for cmd, spoke, picked, n in pool.map(left_out, [(i, r, a.guard, env) for i, r in enumerate(rows)]):
            started += picked
            tried += n
            for name, said in spoke:
                missed += 1
                print("MISSED %s\n  command: %s\n  said: %s" % (name, cmd[:300].replace("\n", "\\n"), said.replace("\n", " ")), flush=True)
    print("%d commands; the front would start %.1f of %d guards on average; %d left-out guards run; %d had something to say"
          % (len(rows), started / max(1, len(rows)), len(ROWS), tried, missed))
    return 1 if missed else 0


ROWS = front.guards()
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=("gather", "run"))
    ap.add_argument("out")
    ap.add_argument("--since", default="2026-11-23")
    ap.add_argument("--until", default="2026-12-23")
    ap.add_argument("--quiet-sample", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--guard")
    ap.add_argument("--part")
    args = ap.parse_args()
    raise SystemExit(gather(args) if args.verb == "gather" else run(args))

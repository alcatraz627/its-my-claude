"""Turns a project's session transcripts into spines and packs them into groups a seat can read whole.

A spine keeps what the owner typed, what the agent said and which tools ran, and
drops tool output. Groups follow date order, and the last session of a group
opens the next one, so a correction can see the work it corrects.

  pack.py --transcripts DIR --out DIR [--cap 110000] [--min-bytes 200000]
          [--since YYYY-MM-DD] [--session ID ...] [--skip ID ...]

Prints one line per group, then writes groups.json and spines/ under --out.
"""
import argparse
import datetime
import glob
import json
import os
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--transcripts", required=True, help="folder of <session>.jsonl files")
ap.add_argument("--out", required=True)
ap.add_argument("--cap", type=int, default=110_000, help="estimated tokens per group")
ap.add_argument("--min-bytes", type=int, default=200_000, help="skip transcripts smaller than this")
ap.add_argument("--since", help="only sessions changed on or after this date")
ap.add_argument("--session", action="append", default=[], help="only these session id prefixes")
ap.add_argument("--skip", action="append", default=[], help="session id prefixes to leave out")
args = ap.parse_args()

os.makedirs(args.out + "/spines", exist_ok=True)
here = os.path.dirname(os.path.abspath(__file__))
since = datetime.datetime.fromisoformat(args.since).timestamp() if args.since else 0

sessions = []
for path in sorted(glob.glob(args.transcripts.rstrip("/") + "/*.jsonl"), key=os.path.getmtime):
    sid = os.path.basename(path)[:8]
    if args.session and not any(sid.startswith(s[:8]) for s in args.session):
        continue
    if any(sid.startswith(s[:8]) for s in args.skip):
        continue
    if not args.session and (os.path.getsize(path) < args.min_bytes or os.path.getmtime(path) < since):
        continue
    out = f"{args.out}/spines/spine-{sid}.md"
    res = subprocess.run([sys.executable, here + "/spine.py", path, out], capture_output=True, text=True)
    if res.returncode != 0:
        print("spine failed", sid, res.stderr.strip()[-200:], file=sys.stderr)
        continue
    info = json.loads(res.stdout)
    sessions.append((sid, out, info["est_tokens"], info["stats"].get("owner", 0)))

groups, cur, size = [], [], 0
for s in sessions:
    if cur and size + s[2] > args.cap:
        groups.append(cur)
        cur, size = [cur[-1]], cur[-1][2]
    cur.append(s)
    size += s[2]
if cur:
    groups.append(cur)

manifest = []
for i, g in enumerate(groups, 1):
    manifest.append(
        {
            "group": i,
            "carry_in": g[0][0] if i > 1 else None,
            "sessions": [s[0] for s in g],
            "files": [s[1] for s in g],
            "tokens": sum(s[2] for s in g),
        }
    )
    print(i, sum(s[2] for s in g), [f"{s[0]}:{s[3]}" for s in g])
json.dump(manifest, open(args.out + "/groups.json", "w"), indent=1)
print("sessions", len(sessions), "groups", len(groups), "tokens", sum(s[2] for s in sessions))

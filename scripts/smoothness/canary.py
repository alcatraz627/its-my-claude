#!/usr/bin/env python3
"""Checks whether a watcher can really see stutter before its word on a real recording counts.

  canary.py make DIR [--seed N]        DIR/watch/clip.mp4 to show, DIR/key.json to keep back
  canary.py score KEY.json ANSWER      ANSWER is the watcher's reply holding a JSON list of
                                       {"kind", "start_s", "duration_ms", "what"}
  canary.py prompt                     the question to ask, with no hint of what is planted

Show the watcher only the watch folder. Guide: ~/.claude/conventions/smoothness-testing.md
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEAR = 0.15          # seconds a reported start may be off; a fault's own span also counts as near
PROMPT = """Watch clip.mp4 with your native video tool only. Do not extract frames yourself, read file data, or look at any other file.
It records somebody using an app panel. Judge it as a person would. Look at every scroll, drag and change at 60 frames a second, not only the parts that look wrong.
List everything that is not smooth or does not load cleanly: freezes, choppy stretches, jumps, lag behind the pointer, late or uneven or wrong content, things that shift.
Things that are only slow, still or animated on purpose are not faults; a wrong report counts against you as much as a miss.
End with one JSON list in a json code block, one item per fault:
{"kind": "freeze|low frame rate|jump|late content|uneven loading|layout jump|wrong content flash|lag|other", "start_s": 0.00, "duration_ms": 0, "what": "what is seen, with the words on screen"}
For lag, duration_ms is how long the lagging movement lasts, and "what" says how far behind it runs in ms. Do not spawn agents, ignore any task board, then stop."""


def answers(text):
    found = re.findall(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.S) or re.findall(r"(\[\s*\{.*\}\s*\]|\[\s*\])", text, re.S)
    if not found:
        sys.exit("canary: no JSON list in the answer")
    return json.loads(found[-1])


def score(key, said):
    """Pairs each planted fault with the closest unused report. What is left over is a false alarm."""
    left, rows = list(said), []
    for f in key["faults"]:
        a, b = f["start_s"] - NEAR, f["start_s"] + f["duration_ms"] / 1000 + NEAR
        near = [s for s in left if a <= s["start_s"] <= b]
        near.sort(key=lambda s: (s["kind"] != f["kind"], abs(s["start_s"] - f["start_s"])))
        hit = near[0] if near else None
        if hit:
            left.remove(hit)
        rows.append((f, hit))
    return rows, left


def main(argv):
    if argv[:1] == ["prompt"]:
        print(PROMPT)
    elif argv[:1] == ["make"] and len(argv) > 1:
        out = Path(argv[1]).expanduser().resolve()
        (out / "watch").mkdir(parents=True, exist_ok=True)
        tool = out / "canary-bin"
        subprocess.run(["/usr/bin/swiftc", "-O", "-suppress-warnings", "-o", tool, HERE / "canary.swift"], check=True)
        seed = argv[argv.index("--seed") + 1:][:1] if "--seed" in argv else []
        subprocess.run([tool, out / "watch/clip.mp4", out / "key.json", *seed], check=True)
    elif argv[:1] == ["score"] and len(argv) == 3:
        rows, extra = score(json.loads(Path(argv[1]).read_text()), answers(Path(argv[2]).read_text()))
        hits = [(f, s) for f, s in rows if s]
        for f, s in rows:
            got = f"{s['kind']}, {s['start_s'] - f['start_s']:+.2f} s, {s['duration_ms']} ms" if s else "MISSED"
            print(f"{f['start_s']:6.2f} s  {f['kind']:<20} {f['duration_ms']:>5} ms   {got}")
        for s in extra:
            print(f"{s['start_s']:6.2f} s  FALSE ALARM: {s['kind']}, {s['what']}")
        print(f"found {len(hits)} of {len(rows)}, named right {sum(s['kind'] == f['kind'] for f, s in hits)}, false alarms {len(extra)}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])

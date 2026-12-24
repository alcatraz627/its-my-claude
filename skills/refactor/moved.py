#!/usr/bin/env python3
"""Shows what a move changed, so a reviewer reads a short list instead of every moved line.

  moved.py --from REF FILE...                 the files as they were at REF, against the same paths now
  moved.py --from REF OLD... --to NEW...      when the code went to other files
  moved.py ... --swap 'this\\.app\\.=>app.'     a rename the move needed, applied to both sides (repeat as needed)

It prints the lines that are only on one side, and the seams: two lines that now follow each other and did not before.
A clean move leaves a few import lines and one seam at each cut. A seam inside a function is a line that changed place.
Indentation and blank lines are ignored, so in Python look at the indentation yourself.
Run from the repo. Exit 0 when no line was lost or added, 1 when some were, 2 when it cannot compare.
"""
import argparse
import re
import subprocess
import sys
from collections import Counter


def stop(why):
    print("moved: " + why, file=sys.stderr)
    raise SystemExit(2)


def lines(text, swaps):
    """The lines that hold something, as (number, text), with every rename applied and spaces evened out."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for pattern, put in swaps:
            line = pattern.sub(put, line)
        line = " ".join(line.split())
        if line:
            out.append((n, line))
    return out


def before(ref, file):
    done = subprocess.run(["git", "show", f"{ref}:./{file}"], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else stop(f"{file} is not in {ref}")


def now(file):
    try:
        with open(file, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        stop(f"{file}: {e.strerror}")


def swap(text):
    pattern, mark, put = text.partition("=>")
    if not mark or not pattern:
        stop(f"--swap wants PATTERN=>TEXT, not {text}")
    try:
        return re.compile(pattern), put
    except re.error as e:
        stop(f"--swap {pattern}: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--from", dest="ref", required=True)
    ap.add_argument("--to", nargs="+")
    ap.add_argument("--swap", action="append", default=[])
    a = ap.parse_args()
    swaps = [swap(s) for s in a.swap]
    old = {f: lines(before(a.ref, f), swaps) for f in a.files}
    new = {f: lines(now(f), swaps) for f in (a.to or a.files)}
    was = Counter(t for rows in old.values() for _, t in rows)
    have = Counter(t for rows in new.values() for _, t in rows)
    if not was:
        stop("the old files hold no lines, so there is nothing to compare")
    gone, added = was - have, have - was
    pairs = {(x[1], y[1]) for rows in old.values() for x, y in zip(rows, rows[1:])}
    seams = [(f, y[0], y[1]) for f, rows in new.items() for x, y in zip(rows, rows[1:])
             if (x[1], y[1]) not in pairs and x[1] not in added and y[1] not in added]
    for title, side in (("Only before", gone), ("Only now", added)):
        print(f"{title}: {sum(side.values())}")
        for text, n in side.items():
            print(f"  {text[:170]}" + (f"  ({n} times)" if n > 1 else ""))
    print(f"Seams: {len(seams)}")
    for f, n, text in seams:
        print(f"  {f}:{n}  {text[:150]}")
    print(f"{sum(was.values())} lines before, {sum(have.values())} now")
    return 1 if gone or added else 0


if __name__ == "__main__":
    sys.exit(main())

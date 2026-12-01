#!/usr/bin/env python3
"""Count the distinct design values in a pile of CSS, HTML or component files.

Run it on files the user pasted or the connector fetched (standard library only):
    python3 token-census.py file1.css file2.tsx ...
It prints how many distinct font sizes, colors, radii, shadows and spacing values
appear, with the most common first, and flags a count that is too high. A flag is
a place to look, not a verdict. Values already behind a var(--token) are skipped,
because they are the tokens the census is trying to reach.
"""
import collections
import re
import sys

LIMITS = {"font sizes": 8, "colors": 12, "radii": 3, "shadows": 4}
FONT = re.compile(r"font-size\s*:\s*([^;}\"']+)", re.I)
RADIUS = re.compile(r"border-radius\s*:\s*([^;}\"']+)", re.I)
SHADOW = re.compile(r"box-shadow\s*:\s*([^;}\"']+)", re.I)
SPACING = re.compile(r"(?:margin|padding|gap)(?:-[a-z]+)?\s*:\s*([^;}\"']+)", re.I)
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|(?:rgb|rgba|hsl|hsla|oklch)\([^)]*\)")


def tally(pattern, text, out):
    for m in pattern.finditer(text):
        value = " ".join(m.group(1).split())
        if "var(" not in value:
            out[value] += 1


def main(paths):
    found = {k: collections.Counter() for k in ("font sizes", "colors", "radii", "shadows", "spacing")}
    for path in paths:
        text = open(path, encoding="utf-8", errors="replace").read()
        tally(FONT, text, found["font sizes"])
        tally(RADIUS, text, found["radii"])
        tally(SHADOW, text, found["shadows"])
        tally(SPACING, text, found["spacing"])
        for c in COLOR.findall(re.sub(r"--[\w-]+\s*:[^;]*;", "", text)):
            found["colors"][c.lower()] += 1
    for name, counter in found.items():
        limit = LIMITS.get(name)
        flag = f"  FLAG: more than {limit}" if limit and len(counter) > limit else ""
        print(f"{name}: {len(counter)} distinct{flag}")
        for value, n in counter.most_common(12):
            print(f"  {n:>4}  {value}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

"""Finds places where a list or table runs straight into the next paragraph.

  python3 check-blocks.py <doc.md>

Markdown folds a paragraph that follows a list item with no blank line into that
item, so the two render as one line. Prints each place with its line number and
exits 1 when there is any; exits 0 when the doc is clean.
"""
import re
import sys

lines = open(sys.argv[1]).read().split("\n")
fence, bad = False, []
for i, l in enumerate(lines[:-1]):
    if l.startswith("```"): fence = not fence; continue
    if fence: continue
    nxt = lines[i + 1]
    is_item = bool(re.match(r"^\s*([-*]|\d+\.) ", l))
    is_row = l.startswith("|")
    if not nxt.strip() or nxt.startswith(("#", "```")):
        continue
    if is_item and not re.match(r"^\s*([-*]|\d+\.) |^\s{2,}\S", nxt):
        bad.append((i + 2, "text runs on from a list item", nxt))
    elif is_row and not nxt.startswith("|"):
        bad.append((i + 2, "text runs on from a table", nxt))
for n, why, text in bad:
    print(f"{sys.argv[1]}:{n}: {why}: {text[:70]}")
print(f"blocks   {len(bad)} place(s) where a list or table runs into text")
sys.exit(1 if bad else 0)

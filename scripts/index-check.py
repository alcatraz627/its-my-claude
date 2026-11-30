#!/usr/bin/env python3
"""Finds index entries that point at nothing: every path in the first column of the
LOOKUP.md and FOLDERS.md tables must exist under ~/.claude.

Writes the dead entries, one per line as "DOC: path", to the report file (empty when
all resolve) and prints a one-line summary. The session-start health check reads the
report, so a dead entry shows up without anyone running a sweep.

Patterns and command names are skipped: anything with <, *, {, ..., a single
capital X as a stand-in segment, or a bare word with no slash or dot.

Usage: index-check.py [--report PATH]   (default ~/.claude/state/index-check.txt)
"""
import os
import re
import sys

CLAUDE = os.environ.get("INDEX_CHECK_ROOT", os.path.expanduser("~/.claude"))
DOCS = ("LOOKUP.md", "FOLDERS.md")
ROW = re.compile(r"^\|\s*`([^`]+)`")
PATTERN = re.compile(r"[<*{]|\.\.\.|(^|/)X(/|$)")


def dead_entries(doc):
    """The first-column paths in one doc's tables that do not exist."""
    path = os.path.join(CLAUDE, doc)
    if not os.path.exists(path):
        return []
    dead = []
    with open(path, errors="replace") as f:
        for line in f:
            if "AUTO-GENERATED BELOW" in line:
                break   # the census rows are rebuilt from disk, so they cannot go stale
            m = ROW.match(line)
            if not m:
                continue
            entry = m.group(1).strip()
            # A bare word is a command on PATH (zconvert, zap), not a file here.
            if PATTERN.search(entry) or " " in entry or ("/" not in entry and "." not in entry):
                continue
            full = os.path.expanduser(entry) if entry.startswith("~") else os.path.join(CLAUDE, entry)
            if not os.path.lexists(full):
                dead.append(entry)
    return dead


def main(argv):
    report = os.path.join(CLAUDE, "state", "index-check.txt")
    if "--report" in argv:
        report = argv[argv.index("--report") + 1]
    lines = ["%s: %s" % (doc, e) for doc in DOCS for e in dead_entries(doc)]
    os.makedirs(os.path.dirname(report), exist_ok=True)
    with open(report, "w") as f:
        f.write("".join(l + "\n" for l in lines))
    print("index-check: %d dead index entr%s" % (len(lines), "y" if len(lines) == 1 else "ies"))
    for l in lines[:20]:
        print("  " + l)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Answers the two questions a Codex seat fails on: may another one start here today, and what is the model's full name.

  codex-seat.py cap [DIR]     how many seats DIR's project has used today, and its limit; exit 1 when none is left
  codex-seat.py model NAME    the full name for a short one (sol -> gpt-6.2-sol, the newest listed); exit 1 when unknown

The launcher asks before it starts Codex, and the start hook asks again inside it, so both give one answer.
The limit is CODEX_SEAT_CAP, else the entry in seat-caps.json for the longest folder that holds DIR, else 12.
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CODEX_GCC_ROOT") or Path(__file__).resolve().parents[1])
MODELS = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "models_cache.json"
DEFAULT = 12


def limit(folder):
    if os.environ.get("CODEX_SEAT_CAP", "").isdigit():
        return int(os.environ["CODEX_SEAT_CAP"])
    try:
        caps = json.loads((ROOT / "seat-caps.json").read_text())["projects"]
    except (OSError, ValueError, KeyError):
        return DEFAULT
    held = [p for p in caps if folder == p or folder.startswith(p.rstrip("/") + "/")]
    return int(caps[max(held, key=len)]) if held else DEFAULT


def project(folder):
    top = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return top.stdout.strip() or folder


def used(name):
    seen = set()
    try:
        rows = (ROOT / "state" / ("dispatch-%s.jsonl" % datetime.date.today())).read_text().splitlines()
    except OSError:
        return 0
    for row in rows:
        try:
            row = json.loads(row)
        except ValueError:
            continue
        if row.get("project") == name:
            seen.add(row.get("sid"))
    return len(seen)


def cap(folder):
    name = project(os.path.abspath(folder))
    count, most = used(name), limit(name)
    if count < most:
        print("%d of %d seats used today for %s" % (count, most, name))
        return 0
    print("codex seat cap: %d seats already dispatched today for %s (cap %d). Codex did not run. Use a Claude seat, "
          "or on the owner's word raise it in %s" % (count, name, most, ROOT / "seat-caps.json"))
    return 1


def listed(node):
    """Every model slug in the cache, wherever Codex nests it."""
    if isinstance(node, dict):
        if isinstance(node.get("slug"), str):
            yield node["slug"]
        node = list(node.values())
    if isinstance(node, list):
        for part in node:
            yield from listed(part)


def model(name):
    try:
        slugs = sorted(set(listed(json.loads(MODELS.read_text()))))
    except (OSError, ValueError):
        slugs = []
    # Without the list nothing can be judged, and a full name may be newer than the list.
    if not slugs or name in slugs or re.search(r"\d", name):
        print(name)
        return 0
    found = [(tuple(int(n) for n in m.group(1).split(".")), s) for s in slugs
             if (m := re.fullmatch(r"gpt-([\d.]+)-" + re.escape(name), s))]
    if found:
        print(max(found)[1])
        return 0
    print("no Codex model called %s. Models: %s" % (name, ", ".join(slugs)))
    return 1


if __name__ == "__main__":
    verb, given = (sys.argv + ["", ""])[1:3]
    if verb == "cap":
        sys.exit(cap(given or os.getcwd()))
    if verb == "model" and given:
        sys.exit(model(given))
    print(__doc__)
    sys.exit(2)

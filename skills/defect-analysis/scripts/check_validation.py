"""Checks a run's validation record is complete, so "validated" is a count and not a feeling.

Reads RUN_DIR/validation.json and fails when a class lacks any of: a guard named by
a path that exists (or "none" with the search that showed it), a replay count, a
clean-sample count with its seed, an opposite proof, and the command behind each.

  check_validation.py RUN_DIR

Exit 1 with one line per gap. A class with nothing built passes when it says so
in "patch": [] and carries a "not_built" reason.
"""
import json
import os
import re
import sys

run = sys.argv[1].rstrip("/")
path = run + "/validation.json"
if not os.path.exists(path):
    print("missing", path)
    sys.exit(1)
data = json.load(open(path, encoding="utf-8"))
gaps = []


def need(cond, cls, what):
    if not cond:
        gaps.append(f"{cls}: {what}")


for c in data.get("classes", []):
    name = c.get("name", "?")
    need(isinstance(c.get("cards"), int) and c["cards"] >= 1, name, "cards count")
    guard = str(c.get("guard", ""))
    if guard.lower().startswith("none"):
        need(c.get("guard_search"), name, "guard is none but no guard_search command")
    else:
        m = re.match(r"(.+?):(\d+)", guard)
        need(bool(m), name, "guard needs path:line")
        if m:
            need(os.path.exists(os.path.expanduser(m.group(1))), name, f"guard path not found: {m.group(1)}")
    need(c.get("guard_state"), name, "guard_state")
    if not c.get("patch"):
        need(c.get("not_built"), name, "no patch and no not_built reason")
        continue
    for p in c["patch"]:
        need(p.get("shape") and p.get("path"), name, "each patch needs shape and path")
        if p.get("path"):
            need(os.path.exists(os.path.expanduser(p["path"])), name, f"patch path not found: {p['path']}")
    r, s, o = c.get("replay") or {}, c.get("clean") or {}, c.get("opposite") or {}
    unconfirmed = c.get("unconfirmed") or []
    if not (unconfirmed and not r):
        need(isinstance(r.get("caught"), int) and isinstance(r.get("of"), int), name, "replay caught/of")
        need(r.get("command"), name, "replay command")
    need(isinstance(s.get("false_fires"), int) and isinstance(s.get("of"), int), name, "clean false_fires/of")
    need(s.get("of", 0) >= 20 or s.get("fewer_because"), name, "clean sample under 20 with no reason")
    need(s.get("command") and "seed" in s, name, "clean command and seed")
    need(o.get("with_patch") and o.get("without_patch") and o.get("command"), name, "opposite proof")

for g in gaps:
    print(g)
print("classes", len(data.get("classes", [])), "gaps", len(gaps))
sys.exit(1 if gaps else 0)

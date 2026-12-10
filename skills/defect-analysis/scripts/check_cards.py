"""Checks every incident card's owner quote against its session spine and prints the pooled tallies.

A card whose quote is not found word for word in its spine is listed as a miss:
the seat paraphrased or invented it, and the card does not count until fixed.

  check_cards.py RUN_DIR

RUN_DIR holds spines/spine-<sid>.md and cards-*.jsonl. Writes cards-all.json there.
Exit 1 when any quote misses.
"""
import glob
import json
import os
import re
import sys
from collections import Counter

run = sys.argv[1].rstrip("/") + "/"
spines = {
    os.path.basename(p)[6:14]: open(p, encoding="utf-8").read()
    for p in glob.glob(run + "spines/spine-*.md")
}
cards, bad, seen = [], [], set()
for path in sorted(glob.glob(run + "cards-*.jsonl")):
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        c = json.loads(line)
        c["_file"] = os.path.basename(path)
        sid = str(c.get("session", ""))[:8]
        quote = c.get("owner_quote", "")
        key = (sid, quote[:80])
        if key in seen:
            c["_dup"] = True
        seen.add(key)
        if not quote or quote not in spines.get(sid, ""):
            bad.append((c["_file"], c.get("id"), sid))
        cards.append(c)

outcome, kind, sess, guards = Counter(), Counter(), Counter(), Counter()
for c in cards:
    first = str(c.get("guard_outcome") or "?").split()[0].lower()
    outcome[first] += 1
    kind[str(c.get("kind", "?"))] += 1
    sess[str(c.get("session", ""))[:8]] += 1
    for g in re.findall(r"[\w./-]+\.(?:md|sh|py)", str(c.get("guard", ""))):
        guards[os.path.basename(g)] += 1

print("cards", len(cards), "duplicates", sum(1 for c in cards if c.get("_dup")))
print("quote misses", bad)
print("guard outcome", outcome.most_common())
print("kind", kind.most_common())
print("guards named most", guards.most_common(12))
print("repeats across sessions", sum(1 for c in cards if c.get("cross_session_repeat") in (True, "true")))
print("sessions", len(sess))
json.dump(cards, open(run + "cards-all.json", "w"), ensure_ascii=False)
sys.exit(1 if bad else 0)

"""What keep-warm pings actually cost, at Opus 5.5 list price, from keep-warm's ping-health log."""
import json, os, statistics

rows = []
for l in open(os.path.expanduser("~/.claude/keepwarm/events.jsonl")):
    try:
        e = json.loads(l)
    except ValueError:
        continue
    if e.get("ev") == "ping-health" and "cache_read" in e:
        r, w = e.get("cache_read") or 0, e.get("cache_creation") or 0
        rows.append((e.get("verdict"), r, w, (r * 0.2 + w * 4 * 2) / 1e6))
print("pings", len(rows))
for v in sorted({r[0] for r in rows}):
    sub = [r for r in rows if r[0] == v]
    costs = sorted(r[3] for r in sub)
    print(f"{v}: n={len(sub)} median ${statistics.median(costs):.3f} p90 ${costs[int(len(costs)*.9)]:.3f} "
          f"median read {statistics.median(r[1] for r in sub):,.0f} median write {statistics.median(r[2] for r in sub):,.0f}")

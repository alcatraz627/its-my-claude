"""Does the Claude 5h limit count cache reads at list price or as raw tokens?

Bins every gap between two 5h readings into ~10-minute stretches, then fits the percentage rise
against two single-number models: list-price dollars, and raw token count. The model that
explains the rises better is how the limit weighs tokens.
"""
import json, os, glob, datetime, sys

H = os.path.expanduser("~/.claude")
sys.path.insert(0, f"{H}/scripts/facts/sources")
from listprice import price  # noqa: E402

hist = [json.loads(l) for l in open(f"{H}/facts/history/claude.five_hour.jsonl")]
t0 = hist[0]["at"]
seen, msgs, unpriced = set(), [], 0
for p in glob.glob(f"{H}/projects/*/*.jsonl") + glob.glob(f"{H}/projects/*/*/subagents/*.jsonl"):
    if os.path.getmtime(p) < t0:
        continue
    for l in open(p, errors="ignore"):
        if '"usage"' not in l:
            continue
        try:
            o = json.loads(l)
        except ValueError:
            continue
        m = o.get("message") or {}
        u, ts, mid = m.get("usage"), o.get("timestamp"), m.get("id")
        if not u or not ts or (mid and mid in seen):
            continue
        seen.add(mid)
        t = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
        if t < t0:
            continue
        d = price(m.get("model", ""), u)
        if d is None:
            unpriced += 1
            continue
        raw = sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                           "cache_creation_input_tokens"))
        nonread = raw - (u.get("cache_read_input_tokens") or 0)
        msgs.append((t, d, raw, nonread))
msgs.sort()

bins, acc, start = [], None, None
for a, b in zip(hist, hist[1:]):
    if a["resets_at"] != b["resets_at"]:
        acc = None
        continue
    inside = [m for m in msgs if a["at"] < m[0] <= b["at"]]
    if acc is None:
        acc, start = [0, 0.0, 0, 0], a["at"]
    acc = [acc[0] + b["value"] - a["value"], acc[1] + sum(m[1] for m in inside),
           acc[2] + sum(m[2] for m in inside), acc[3] + sum(m[3] for m in inside)]
    if b["at"] - start >= 600:
        bins.append(acc)
        acc = None


def fit(i):
    xs, ys = [b[i] for b in bins], [b[0] for b in bins]
    k = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
    mean = sum(ys) / len(ys)
    r2 = 1 - sum((y - k * x) ** 2 for x, y in zip(xs, ys)) / sum((y - mean) ** 2 for y in ys)
    return k, r2


print(f"messages {len(msgs)} (unpriced models skipped: {unpriced}), bins {len(bins)}, pct rise {sum(b[0] for b in bins)}")
for name, i, unit in (("list-price dollars", 1, "$"), ("raw tokens", 2, "token"), ("tokens without cache reads", 3, "token")):
    k, r2 = fit(i)
    per = 1 / k if k else float("inf")
    print(f"{name:28s} r2 {r2:+.2f}   1% of the window = {per:,.2f} {unit}")

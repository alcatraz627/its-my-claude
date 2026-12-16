#!/usr/bin/env python3
"""The Claude week and 5 hours as the status line last saw them. Starts nothing; reads one small file.

Only one file is read on purpose. The status line writes two, a moment apart, and a figure from one
beside a reset time from the other would describe a moment that never was."""
import json
import os

PATH = os.path.join(os.environ.get("FACTS_WIDGETS", os.path.expanduser("~/.claude/widgets")), ".limits.json")
with open(PATH) as f:
    kept = json.load(f)
written = os.path.getmtime(PATH)


def reading(window, resets_at):
    """`src_at` is when a session last confirmed the figure, which can be long before the file was written."""
    if not isinstance(window, dict) or window.get("pct") is None:
        return None
    pct = float(window["pct"])
    answer = {"value": round(pct), "unit": "percent", "at": float(window.get("src_at") or written),
              "resets_at": float(resets_at) if resets_at else None}
    if os.environ.get("GCC_WHEN") == "1":
        answer["more"] = {"raw_percent": pct}
    return answer


week = reading(kept.get("week"), kept.get("resets_at_weekly"))
if not week:
    raise SystemExit("the status line has no weekly figure")
print(json.dumps({"claude.week": week,
                  "claude.five_hour": reading(kept.get("5h"), kept.get("resets_at"))
                  or {"value": None, "at": written, "why": "this plan has no 5-hour limit"}}))

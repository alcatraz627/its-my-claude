#!/usr/bin/env python3
"""The Claude week and 5 hours as the status line last saw them. Starts nothing; reads two small files."""
import json
import os

W = os.environ.get("FACTS_WIDGETS", os.path.expanduser("~/.claude/widgets"))


def load(name):
    with open(os.path.join(W, name)) as f:
        return json.load(f)


def reading(window, seen_at):
    if not isinstance(window, dict) or window.get("used_percentage") is None:
        return None
    return {"value": round(float(window["used_percentage"])), "unit": "percent", "at": seen_at,
            "resets_at": float(window["resets_at"]) if window.get("resets_at") else None}


raw, kept = load(".rate-limits-raw.json"), load(".limits.json")
written = os.path.getmtime(os.path.join(W, ".limits.json"))
# src_at is when a session last confirmed the figure, which can be long before the file was written.
week_at = (kept.get("week") or {}).get("src_at") or written
five_at = (kept.get("5h") or {}).get("src_at") or written
week = reading(raw.get("seven_day"), week_at)
if not week:
    raise SystemExit("the status line has no weekly figure")
print(json.dumps({"claude.week": week,
                  "claude.five_hour": reading(raw.get("five_hour"), five_at)
                  or {"value": None, "at": written, "why": "this plan has no 5-hour limit"}}))

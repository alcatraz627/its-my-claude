#!/usr/bin/env python3
"""Claude's week and any single model's own week, as `claude -p /usage` reports them. No model is called."""
import datetime as dt
import json
import os
import re
import subprocess

# No settings, tools or servers are loaded: this only needs the account's own figures.
ARGV = ["claude", "-p", "/usage", "--output-format", "stream-json", "--verbose", "--setting-sources", "",
        "--strict-mcp-config", "--tools", "", "--no-session-persistence"]


def limits(text):
    for line in text.splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        found = ((o.get("usage_report") or {}).get("rate_limits") or {}).get("limits") if isinstance(o, dict) else None
        if found:
            return found
    raise SystemExit("claude gave no usage report")


def main():
    fixed = os.environ.get("FACTS_USAGE_FILE")
    if fixed:
        text = open(fixed).read()
    else:
        path = os.pathsep.join([os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", os.environ.get("PATH", "")])
        r = subprocess.run(ARGV, capture_output=True, text=True, timeout=50, stdin=subprocess.DEVNULL, env=dict(os.environ, PATH=path))
        text = r.stdout
        if r.returncode:
            raise SystemExit("claude stopped with code %d: %s" % (r.returncode, r.stderr.strip()[-150:]))
    out = {}
    for w in limits(text):
        if w.get("group") != "weekly" or w.get("percent") is None:
            continue
        pct = float(w["percent"])
        r = {"value": round(pct), "unit": "percent"}
        if os.environ.get("GCC_WHEN") == "1":
            r["more"] = {"raw_percent": pct}
        if w.get("resets_at"):
            r["resets_at"] = dt.datetime.fromisoformat(w["resets_at"]).timestamp()
        model = ((w.get("scope") or {}).get("model") or {}).get("display_name")
        if w.get("kind") == "weekly_all":
            out["claude.week"] = r
        elif model:
            out["claude.week." + re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")] = r
    if "claude.week" not in out:
        raise SystemExit("the usage report has no weekly figure")
    print(json.dumps(out))


main()

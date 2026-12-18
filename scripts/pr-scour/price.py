#!/usr/bin/env python3
"""What a large-PR scour of one pull request would check, and roughly what it would cost.

Reads the PR's file list (from `gh pr view`, or a saved JSON for tests), says whether the PR
is large enough to offer a scour, which stages apply, and prints one price line per stage plus
a total. It never starts anything; /pr-scour reads its output and asks before spending.

Usage:
  price.py <pr> [--repo OWNER/NAME]        ask gh for the PR
  price.py --from-json FILE                use a saved `gh pr view --json files,additions,deletions` answer
  price.py ... --json                      machine-readable plan for the skill
"""
import argparse
import json
import math
import re
import subprocess
import sys

# A PR is "large" past either number. Starting values from the spec; tune here.
LARGE_FILES = 40
LARGE_LINES = 3000

# Files a person sees on screen: these get the frames and copy stages.
UI_SUFFIXES = (".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".html", ".swift")
# A test is named by a folder or a name part, never a bare substring: "contest" and "inspector" are screens.
TEST_PATH = re.compile(r"(^|/)(tests?|specs?|__tests__|__snapshots__)/|[._-](test|spec)s?\.[^/]+$|\.snap$")

# Rough dollars per seat, measured on this account in Dec 2026. Estimates, not quotes.
SONNET_SEAT = 1.50
SONNET_VERIFY_PER_10 = 0.60
CODEX_REVIEW = 0.0  # subscription quota, not dollars; the line says so

def classify(files):
    ui, tests = [], []
    for f in files:
        p = f["path"].lower()
        if TEST_PATH.search(p):
            tests.append(f["path"])
        elif p.endswith(UI_SUFFIXES):
            ui.append(f["path"])
    return ui, tests

def plan(data, has_criteria=False):
    files = data.get("files", [])
    lines = int(data.get("additions", 0)) + int(data.get("deletions", 0))
    ui, tests = classify(files)
    large = len(files) > LARGE_FILES or lines > LARGE_LINES
    # A finding per 6 files is what PR 125 produced (26 from 145 files); used only to size verify.
    expected = max(5, math.ceil(len(files) / 6))
    stages = [
        {"stage": 0, "name": "Price", "lane": "script", "cost": 0.0, "runs": True},
        {"stage": 1, "name": "Frames", "lane": "sonnet", "cost": SONNET_SEAT if ui else 0.0, "runs": bool(ui),
         "why": f"{len(ui)} UI files" if ui else "no UI files"},
        {"stage": 2, "name": "Copy", "lane": "script, then sonnet", "cost": SONNET_SEAT if ui else 0.0, "runs": bool(ui),
         "why": f"{len(ui)} UI files" if ui else "no UI files"},
        {"stage": 3, "name": "Patterns", "lane": "script, then sonnet", "cost": SONNET_SEAT, "runs": True,
         "why": f"{len(tests)} test files read for bloat"},
        {"stage": 4, "name": "Broad review", "lane": "codex sol", "cost": CODEX_REVIEW, "runs": True,
         "why": "Codex quota, no dollars"},
        {"stage": 5, "name": "Criteria", "lane": "/acceptance check", "cost": SONNET_SEAT if has_criteria else 0.0,
         "runs": has_criteria, "why": "criteria file found" if has_criteria else "no criteria file"},
        {"stage": 6, "name": "Verify", "lane": "sonnet", "cost": round(SONNET_VERIFY_PER_10 * math.ceil(expected / 10), 2),
         "runs": True, "why": f"about {expected} findings expected"},
        {"stage": 7, "name": "Fix-branch review", "lane": "codex sol", "cost": CODEX_REVIEW, "runs": True,
         "why": "after fixes land"},
    ]
    total = round(sum(s["cost"] for s in stages if s["runs"]), 2)
    return {"files": len(files), "lines": lines, "ui_files": len(ui), "test_files": len(tests),
            "large": large, "stages": stages, "total": total}

def render(p):
    size = f"{p['files']} files, {p['lines']} changed lines, {p['ui_files']} UI, {p['test_files']} test"
    head = "large PR: a scour is worth offering" if p["large"] else "not large: a normal review covers it"
    out = [f"{size}. {head} (over {LARGE_FILES} files or {LARGE_LINES} lines)."]
    for s in p["stages"]:
        mark = "run " if s["runs"] else "skip"
        cost = "$0" if s["cost"] == 0 else f"~${s['cost']:.2f}"
        why = f"  {s['why']}" if s.get("why") else ""
        out.append(f"  {mark} {s['stage']} {s['name']:<18} {s['lane']:<22} {cost:>7}{why}")
    out.append(f"price: about ${p['total']:.2f} in Claude seats, plus two Codex reviews from quota")
    return "\n".join(out)

def gh(args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()}")
    return r.stdout

def fetch(pr, repo):
    # `gh pr view --json files` stops at 100 files, so the list comes from the paginated
    # files endpoint and is checked against the PR's own count.
    view = ["pr", "view", str(pr), "--json", "additions,deletions,changedFiles"]
    data = json.loads(gh(view + (["--repo", repo] if repo else [])))
    slug = repo or "{owner}/{repo}"
    # Each name comes back as one JSON string per line, so a space or a newline inside a name survives.
    raw = gh(["api", "--paginate", f"repos/{slug}/pulls/{pr}/files", "--jq", ".[].filename | @json"])
    names = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if len(names) != data["changedFiles"]:
        sys.exit(f"PR {pr} lists {len(names)} files but says it changes {data['changedFiles']}; not pricing a partial list")
    data["files"] = [{"path": n} for n in names]
    return data

def main(argv=None):
    ap = argparse.ArgumentParser(description="Price a large-PR scour")
    ap.add_argument("pr", nargs="?")
    ap.add_argument("--repo")
    ap.add_argument("--from-json")
    ap.add_argument("--criteria", action="store_true", help="the PR has an acceptance criteria file")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.from_json:
        with open(a.from_json) as fh:
            data = json.load(fh)
    elif a.pr:
        data = fetch(a.pr, a.repo)
    else:
        ap.error("give a PR number or --from-json FILE")
    p = plan(data, a.criteria)
    print(json.dumps(p, indent=1) if a.json else render(p))
    return 0

if __name__ == "__main__":
    sys.exit(main())

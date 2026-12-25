#!/usr/bin/env python3
"""Tells you which of the owner's standards a repo falls under, and checks it against them.

Usage:
  standards.py detect REPO          the layers that apply to REPO, and why
  standards.py audit REPO [--json]  every row of those layers: pass, fail, or to check by hand
  standards.py all TYPE [ROOT]      every repo of one type under ROOT (default ~/Code), audited
  standards.py new TYPE DIR         start a project: write the base layer's files, never overwriting
  standards.py layers               the layers and the doc each one comes from

The rows live in ~/.claude/conventions/project-standards.rows.json; the reasons for them in
~/.claude/conventions/project-standards.md. Exit status: the number of failing rows (audit, all).
"""
import fnmatch
import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
ROWS = HOME / ".claude/conventions/project-standards.rows.json"
SKIP_DIRS = {".git", ".build", "build", "dist", "node_modules", "Pods", "DerivedData", ".gradle",
             "__pycache__", ".venv", "venv", ".next", "target", ".claude", "vendor"}
MAX_FILES = 4000


def load():
    return json.loads(ROWS.read_text())["layers"]


def expand(pattern):
    """Expands one level of {a,b} braces, which fnmatch does not understand."""
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    return [p for alt in m.group(1).split(",") for p in expand(pattern[:m.start()] + alt + pattern[m.end():])]


@functools.lru_cache(maxsize=256)
def files(repo, pattern):
    """Files under repo matching a glob, skipping build and vendor folders. Cached, since
    many rows search the same globs."""
    pats = expand(pattern)
    out = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(".app")]
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), repo)
            if any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(n, p.split("/")[-1]) and "/" not in p.replace("**/", "")
                   for p in pats):
                out.append(Path(root) / n)
                if len(out) >= MAX_FILES:
                    return out
    return out


def grep(repo, regex, pattern, first_lines=None, except_=None, skip_files=None, own=False):
    """Returns "file:line" of the first match, or None. `skip_files` is a regex on file names
    to leave out (test and probe files hold strings that never reach a screen). `own` leaves
    out copied code in Vendor/, which says what a shared kit can do, not what this app is."""
    rx = re.compile(regex, re.M)
    ex = re.compile(except_) if except_ else None
    skip = re.compile(skip_files) if skip_files else None
    for f in files(repo, pattern):
        if skip and skip.search(f.name) or own and "Vendor" in f.relative_to(repo).parts:
            continue
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        if first_lines:
            text = "\n".join(text.splitlines()[:first_lines])
        for m in rx.finditer(text):
            if ex and ex.search(m.group(0)):
                continue
            return f"{f.relative_to(repo)}:{text.count(chr(10), 0, m.start()) + 1}"
    return None


def matches(repo, rule):
    """Whether a detect rule holds for a repo, with the reason."""
    if rule.get("always"):
        return True, "every repo"
    if "unless" in rule and matches(repo, rule["unless"])[0]:
        return False, ""
    if "any" in rule:
        for r in rule["any"]:
            ok, why = matches(repo, r)
            if ok:
                return True, why
        return False, ""
    if "path_contains" in rule:
        return (rule["path_contains"] in str(repo) + "/"), f"lives under {rule['path_contains']}"
    if "exists" in rule:
        hit = next((p for p in rule["exists"] if (repo / p).exists()), None)
        return (hit is not None), f"has {hit}"
    if "grep" in rule:
        hit = grep(repo, rule["grep"], rule["in"], own=True)
        return (hit is not None), f"{hit} matches"
    return False, ""


def detect(repo, layers):
    return [(name, why) for name, layer in layers.items() for ok, why in [matches(repo, layer["detect"])] if ok]


def check(repo, row):
    c = row["check"]
    if "manual" in c:
        return "check", c["manual"]
    if "exists" in c:
        hit = next((p for p in c["exists"] if (repo / p).exists()), None)
        return ("pass", hit) if hit else ("fail", "none of " + ", ".join(c["exists"]))
    if "grep" in c:
        hit = grep(repo, c["grep"], c["in"], c.get("first_lines"), c.get("except"), c.get("skip_files"))
        if c.get("absent"):
            return ("fail", f"found at {hit}") if hit else ("pass", "none found")
        return ("pass", hit) if hit else ("fail", f"nothing matches in {c['in']}")
    if "cmd" in c:
        r = subprocess.run(c["cmd"], shell=True, cwd=repo, capture_output=True, text=True, timeout=120)
        return ("pass" if r.returncode == 0 else "fail"), f"exit {r.returncode}"
    return "check", "no check defined"


def audit(repo, layers, as_json=False, quiet=False):
    found = detect(repo, layers)
    results = []
    for name, why in found:
        for row in layers[name]["rows"]:
            status, evidence = check(repo, row)
            results.append({"layer": name, "id": row["id"], "says": row["says"], "status": status, "evidence": evidence})
    fails = sum(r["status"] == "fail" for r in results)
    if as_json:
        print(json.dumps({"repo": str(repo), "layers": [{"layer": n, "why": w} for n, w in found], "rows": results}, indent=1))
    elif not quiet:
        print(f"{repo}")
        print("  layers: " + "; ".join(f"{n} ({w})" for n, w in found))
        for name, _ in found:
            print(f"  -- {layers[name]['title']}: {layers[name]['doc']}")
            for r in (x for x in results if x["layer"] == name):
                mark = {"pass": "ok   ", "fail": "FAIL ", "check": "check"}[r["status"]]
                print(f"    {mark} {r['says']}  [{r['evidence']}]")
        checks = sum(r["status"] == "check" for r in results)
        print(f"  {sum(r['status'] == 'pass' for r in results)} pass, {fails} fail, {checks} to check by hand")
    return fails, results


def repos_under(root):
    """Git repositories under root, not descending into one once found. A worktree (whose
    .git is a file) is a second checkout of a repo already counted, so it is left out."""
    out = []
    for dirpath, dirs, _ in os.walk(root):
        if os.path.isfile(os.path.join(dirpath, ".git")):
            dirs[:] = []
            continue
        if ".git" in dirs:
            out.append(Path(dirpath))
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
    return out


SCAFFOLD = {
    "README.md": "<p align=\"center\"><img src=\"assets/banner.svg\" alt=\"{name}\" width=\"720\"></p>\n\n# {name}\n\nOne line on what it does for you.\n\n## Quick start\n\n```bash\n# the commands that build and run it\n```\n\n## Documentation\n\n| Document | What it holds |\n|---|---|\n| [AGENTS.md](AGENTS.md) | how to work on this repo |\n| [CHANGELOG.md](CHANGELOG.md) | what changed, newest first |\n",
    "AGENTS.md": "# {name} agent guide\n\nReader: an agent about to change this repo.\n\n## Layout\n\n| Part | Code | Job |\n|---|---|---|\n\n## Build, run, test\n\n```bash\n```\n\n## Before calling a change done\n\n## Release\n\n## Constraints\n\n- The standard (~/.claude/conventions/project-standards.md) is a floor, not a ceiling. Name here what gives this project its character, so no later change flattens it.\n",
    "CHANGELOG.md": "# Changelog\n\nNewest first.\n\n## Unreleased\n",
    "VERSION": "0.1.0\n",
    ".gitignore": ".DS_Store\n.build/\nbuild/\ndist/\nnode_modules/\n.env\n",
    "docs/README.md": "# {name} docs\n\nThe index of everything longer than the README.\n",
    "tests/README.md": "# Tests\n\nOne command runs them all; name it in AGENTS.md.\n",
}


def new(kind, target, layers):
    if kind not in layers:
        sys.exit(f"unknown type {kind}; one of: {', '.join(layers)}")
    target.mkdir(parents=True, exist_ok=True)
    name = target.name
    for rel, body in SCAFFOLD.items():
        p = target / rel
        if p.exists():
            print(f"  kept     {rel} (already there)")
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body.replace("{name}", name))
        print(f"  wrote    {rel}")
    if not (target / "LICENSE").exists():
        print("  missing  LICENSE: pick one (MIT is the account default) and add it")
    print(f"\nNext: read {layers['base']['doc']} and {layers[kind]['doc']}, then run: standards.py audit {target}")


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    layers = load()
    verb = argv[1]
    if verb == "layers":
        for n, l in layers.items():
            print(f"{n:12} {l['title']:36} {l['doc']}")
        return 0
    if verb == "detect" and len(argv) > 2:
        for n, why in detect(Path(argv[2]).resolve(), layers):
            print(f"{n:12} {why}")
        return 0
    if verb == "audit" and len(argv) > 2:
        fails, _ = audit(Path(argv[2]).resolve(), layers, as_json="--json" in argv)
        return min(fails, 125)
    if verb == "all" and len(argv) > 2:
        kind = argv[2]
        root = Path(argv[3]).expanduser() if len(argv) > 3 else HOME / "Code"
        repos = [r for r in repos_under(root) if matches(r, layers[kind]["detect"])[0]]
        print(f"{len(repos)} {layers[kind]['title']} repos under {root}:\n")
        total = 0
        for r in repos:
            fails, results = audit(r, {k: v for k, v in layers.items() if k in ("base", kind)}, quiet=True)
            total += fails
            bad = [x["id"] for x in results if x["status"] == "fail"]
            print(f"  {r}  {fails} fail" + (f": {', '.join(bad)}" if bad else ""))
        return min(total, 125)
    if verb == "new" and len(argv) > 3:
        new(argv[2], Path(argv[3]).expanduser().resolve(), layers)
        return 0
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

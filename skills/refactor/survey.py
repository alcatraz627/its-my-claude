#!/usr/bin/env python3
"""Where a repo hurts, from its own history: files that are big and keep changing, files that
always change together, and blocks that exist twice. Reads git and the files; writes nothing.

  survey.py [REPO or a folder in it] [--under DIR] [--skip GLOB] [--tests GLOB] [--days 90] [--top 15] [--block 20] [--json]

It gives leads. Read the file before calling any of them a problem.
"""
import argparse
import collections
import fnmatch
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

CODE = set("py js mjs cjs ts tsx jsx swift rs go java kt rb sh bash zsh css scss html vue svelte c h cc cpp hpp m mm sql php".split())
SKIP = re.compile(r"(^|/)(node_modules|vendor|Vendor|dist|build|out|target|third_party|\.venv|__pycache__)/|\.min\.|\.lock$|-lock\.")
TEST = re.compile(r"(^|/)(tests?|e2e|spec|checks|__tests__|fixtures)/|[._-](test|spec|walk)\.|(^|/)test_")
JOINED = re.compile(r"^\s*// (\.\./)*[\w./@-]+/[\w.@-]+\.(ts|tsx|js|jsx|mjs|css)$")  # what a bundler writes above each file it joined
CLAIM = re.compile(r"\b(assert\w*|expect|check|ok|XCTAssert\w*)\s*\(|^\s*assert\b")
FIX = re.compile(r"\b(fix|fixes|fixed|bug|regress\w*|broken|revert\w*)\b", re.I)


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")
    if done.returncode:
        sys.exit(f"survey: git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def built(text, lines):
    """A bundle has very long lines, names the files it joined, or says it is generated at the top."""
    if not lines:
        return False
    return (len(text) / len(lines) > 160 or bool(re.match(r'(?:"use strict";)?\s*(?:\(\(\)=>\{|!function\()', text)) or sum(1 for line in lines if JOINED.match(line)) >= 5
            or bool(re.search(r"@generated|auto-?generated|do not edit", "\n".join(lines[:5]), re.I)))


def sources(repo, under, skip):
    """Tracked source files a person writes: no vendored, generated or minified ones."""
    kept, left = {}, []
    for name in git(repo, "ls-files", "-z", "--", under or ".").split("\0"):
        file = repo / name
        if not name or name.rsplit(".", 1)[-1] not in CODE or SKIP.search(name) or file.is_symlink() or not file.is_file():
            continue
        text = file.read_text(errors="replace")
        lines = text.splitlines()
        if any(fnmatch.fnmatch(name, glob) for glob in skip) or built(text, lines):
            left.append(name)
            continue
        kept[name] = lines
    return kept, left


def tests_of(files, globs):
    """Files that are tests: named like one, named by the caller, or full of assertions."""
    out = set()
    for name, lines in files.items():
        claims = sum(1 for line in lines if CLAIM.search(line))
        if TEST.search(name) or any(fnmatch.fnmatch(name, g) for g in globs) or (claims >= 20 and claims / len(lines) > 0.12):
            out.add(name)
    return out


def history(repo, days, known):
    """One entry per commit: whether it was a fix, and which known files it touched."""
    out = []
    for block in git(repo, "log", f"--since={days} days ago", "--no-merges", "--name-only", "--format=%x00%s").split("\0")[1:]:
        subject, _, rest = block.partition("\n")
        files = [f for f in rest.split("\n") if f in known]
        if files:
            out.append((bool(FIX.search(subject)), files))
    return out


def together(commits, counts, tests, top):
    """Pairs that change in the same commit most of the time. A commit over 12 files says nothing about a pair."""
    pairs = collections.Counter()
    for _fix, files in commits:
        if len(files) <= 12:
            pairs.update(itertools.combinations(sorted(set(files)), 2))
    rows = []
    for (a, b), n in pairs.items():
        share = n / min(counts[a], counts[b])
        if n >= 4 and share >= 0.5 and (a in tests) == (b in tests):
            rows.append({"a": a, "b": b, "commits": n, "share": round(share, 2)})
    return sorted(rows, key=lambda r: (-r["commits"], -r["share"]))[:top]


def twice(files, size, top):
    """Runs of SIZE or more non-blank lines found in two places, longest first."""
    seen, runs = {}, {}
    for name, lines in files.items():
        body = [(i + 1, line.strip()) for i, line in enumerate(lines) if line.strip()]
        for at in range(len(body) - size + 1):
            key = hash(tuple(text for _n, text in body[at:at + size]))
            if key not in seen:
                seen[key] = (name, at, body[at][0])
                continue
            other, there, line = seen[key]
            if other == name and at - there < size:
                continue
            # Windows on the same diagonal are one longer copy.
            run = runs.setdefault((other, name, at - there), {"a": other, "a_line": line, "b": name, "b_line": body[at][0], "lines": size, "last": at})
            if at != run["last"]:
                run["lines"] += at - run["last"] if at - run["last"] < size else 0
                run["last"] = at
    rows = sorted(runs.values(), key=lambda r: -r["lines"])[:top]
    return [{k: v for k, v in r.items() if k != "last"} for r in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--under", help="only files under this folder of the repo")
    ap.add_argument("--skip", action="append", default=[], metavar="GLOB", help="leave these files out (repeatable), for built files it does not spot")
    ap.add_argument("--tests", action="append", default=[], metavar="GLOB", help="count these files as tests (repeatable), for tests it does not spot")
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--block", type=int, default=20, help="shortest repeated block, in non-blank lines")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    asked = Path(a.repo).expanduser().resolve()
    repo = Path(git(asked, "rev-parse", "--show-toplevel").strip()).resolve()
    a.under = a.under or (str(asked.relative_to(repo)) if asked != repo else None)
    files, left = sources(repo, a.under, a.skip)
    if not files:
        sys.exit("survey: no tracked source files there")
    tests = tests_of(files, a.tests)
    commits = history(repo, a.days, files)
    counts, fixes = collections.Counter(), collections.Counter()
    for fix, touched in commits:
        for f in set(touched):
            counts[f] += 1
            fixes[f] += fix
    ranked = [f for f in sorted(files, key=lambda f: -len(files[f]) * counts[f]) if counts[f]]
    row = lambda f: {"file": f, "lines": len(files[f]), "commits": counts[f], "fixes": fixes[f]}
    result = {
        "repo": str(repo), "days": a.days, "files": len(files), "lines": sum(map(len, files.values())), "commits": len(commits), "left_out": left,
        "hot": [row(f) for f in ranked if f not in tests][:a.top],
        "hot_tests": [row(f) for f in ranked if f in tests][:max(3, a.top // 3)],
        "together": together(commits, counts, tests, a.top),
        "twice": twice(files, a.block, a.top),
    }
    if a.json:
        print(json.dumps(result, indent=1))
        return
    print(f"{result['files']} source files, {result['lines']} lines, {len(commits)} commits in {a.days} days. Left out as built or generated: {len(left)}")
    for title, rows in (("Big and always changing", result["hot"]), ("The same, tests", result["hot_tests"])):
        print(f"\n{title}\n lines  commits  'fix' in subject  file")
        for r in rows:
            print(f"{r['lines']:6}  {r['commits']:7}  {r['fixes']:16}  {r['file']}")
    print("\nChange together (4+ commits, over half of the quieter file's)\ncommits  share  files")
    for r in result["together"]:
        print(f"{r['commits']:7}  {r['share']:5.0%}  {r['a']}  +  {r['b']}")
    print(f"\nIn two places ({a.block}+ lines)\n lines  where")
    for r in result["twice"]:
        print(f"{r['lines']:6}  {r['a']}:{r['a_line']}  =  {r['b']}:{r['b_line']}")


if __name__ == "__main__":
    main()

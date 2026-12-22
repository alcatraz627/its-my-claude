#!/usr/bin/env python3
"""Where a repo hurts, from its own history: files that are big and keep changing, files that
always change together, blocks that exist twice, and constants set in several files. First it says which branch it read and who
else is at work there. It reads git only, never fetches and writes nothing.

  survey.py [REPO or a folder in it] [--at REF] [--under DIR] [--skip GLOB] [--tests GLOB]
            [--days 90] [--top 15] [--block 20] [--json]

A folder left on an old branch is not what the repo is now, so when it is behind the main branch
the main branch is read instead, and the first lines say so. Unsaved edits are listed, not counted.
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
# Only what is always somebody else's code. A tracked build/ or target/ is often a person's own scripts.
SKIP = re.compile(r"(^|/)(node_modules|vendor|Vendor|third_party|\.venv|__pycache__|\.claude/output)/|\.min\.|\.lock$|-lock\.")
HUGE = 2_000_000  # bytes; no person keeps a source file this size by hand
TEST = re.compile(r"(^|/)(tests?|e2e|spec|checks|__tests__|fixtures)/|[._-](test|spec|walk)\.|(^|/)test_")
JOINED = re.compile(r"^\s*// (\.\./)*[\w./@-]+/[\w.@-]+\.(ts|tsx|js|jsx|mjs|css)$")  # what a bundler writes above each file it joined
CONSTANT = re.compile(r"^\s*(?:(?:export|public|private|static|final|readonly|const|let|var)\s+)*([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\s*(?::[^=]+)?=(?!=)")
CLAIM = re.compile(r"\b(assert\w*|expect|check|ok|XCTAssert\w*)\s*\(|^\s*assert\b")
FIX = re.compile(r"\b(fix|fixes|fixed|bug|regress\w*|broken|revert\w*)\b", re.I)


def run(repo, *args):
    # Without quotePath off, git writes a name such as café.py in escapes and it matches nothing.
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args], capture_output=True, text=True, errors="replace")


def git(repo, *args):
    done = run(repo, *args)
    if done.returncode:
        sys.exit(f"survey: git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def ask(repo, *args):
    """Like git(), but an error is an empty answer."""
    done = run(repo, *args)
    return done.stdout.strip() if done.returncode == 0 else ""


def ahead(repo, a, b):
    """How many commits A has that B has not."""
    return int(ask(repo, "rev-list", "--count", f"{b}..{a}") or 0)


def newest(repo):
    """The repo as it stands: this folder's commit, unless the main branch has moved on past it. With how far behind the folder is."""
    remote = ask(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    names = [remote.partition("/")[2], remote] if remote else ["main", "origin/main", "master", "origin/master"]
    mains = [n for n in names if n and ask(repo, "rev-parse", "--verify", "-q", n + "^{commit}")][:2]
    if not mains:
        return "HEAD", 0
    best = mains[0]
    if len(mains) > 1 and ahead(repo, mains[1], best):
        best = mains[1]  # GitHub has commits this Mac's copy of the branch has not
    behind = ahead(repo, best, "HEAD")
    return (best, behind) if behind else ("HEAD", 0)


def company(repo, at, under, days=3):
    """Who else is at work: branches with new commits that `at` has not, and worktrees with unsaved edits."""
    where = ["--", under] if under else []
    trees, one = [], {}
    for line in [*ask(repo, "worktree", "list", "--porcelain").split("\n"), ""]:
        key, _, value = line.partition(" ")
        if key:
            one[key] = value
            continue
        if one and "prunable" not in one and "bare" not in one:
            edits = [x for x in ask(one["worktree"], "status", "--porcelain", "--untracked-files=no", *where).split("\n") if x]
            trees.append({"path": one["worktree"], "branch": one.get("branch", "detached").replace("refs/heads/", ""), "edits": len(edits)})
        one = {}
    branches, seen = [], set()
    for ref in ask(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname)", "--no-merged", at, "refs/heads", "refs/remotes").split("\n")[:60]:
        name = re.sub(r"^refs/(heads|remotes/[^/]+)/", "", ref)
        if not ref or name in seen or name == "HEAD":
            continue
        seen.add(name)
        fresh = ask(repo, "log", "--oneline", "--no-merges", f"--since={days} days ago", ref, "--not", at, *where)
        if fresh:
            branches.append({"branch": name, "commits": len(fresh.split("\n"))})
    return trees, branches


def built(text, lines):
    """A bundle has very long lines, names the files it joined, or says it is generated at the top."""
    if not lines:
        return False
    return (len(text) / len(lines) > 160 or bool(re.match(r'(?:"use strict";)?\s*(?:\(\(\)=>\{|!function\()', text)) or sum(1 for line in lines if JOINED.match(line)) >= 5
            or text.count("/* @__PURE__ */ new ") >= 2
            or bool(re.search(r"@generated|auto-?generated|do not edit", "\n".join(lines[:5]), re.I)))


def sources(repo, at, under, skip):
    """Source files a person writes, as they are at that commit: no vendored, generated or minified ones."""
    kept, left, want = {}, [], []
    for row in git(repo, "ls-tree", "-r", "-l", "-z", "--full-tree", at, *([under] if under else [])).split("\0"):
        facts, _, name = row.partition("\t")
        if not name or name.rsplit(".", 1)[-1] not in CODE or not facts.startswith("100"):
            continue
        _mode, _kind, blob, size = facts.split()
        if SKIP.search(name) or any(fnmatch.fnmatch(name, glob) for glob in skip) or int(size) > HUGE:
            left.append(name)
        else:
            want.append((name, blob))
    asked = "".join(blob + "\n" for _name, blob in want).encode()
    out = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], input=asked, capture_output=True).stdout
    pos = 0
    for name, _blob in want:
        end = out.index(b"\n", pos)
        size = int(out[pos:end].split()[2])
        text = out[end + 1:end + 1 + size].decode("utf-8", "replace")
        pos = end + size + 2
        lines = text.splitlines()
        if built(text, lines):
            left.append(name)
        else:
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


def history(repo, at, days, known):
    """One entry per commit: whether it was a fix, and which known files it touched, under the names they have now."""
    out, now = [], {}
    for block in git(repo, "log", at, f"--since={days} days ago", "--no-merges", "-M", "--name-status", "--format=%x00%s").split("\0")[1:]:
        subject, _, rest = block.partition("\n")
        files = []
        for line in rest.split("\n"):
            what, *names = line.split("\t")
            if not names:
                continue
            name = now.get(names[-1], names[-1])
            if what.startswith("R"):
                now[names[0]] = name  # commits come newest first, so the older ones use the old name
            if name in known:
                files.append(name)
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
            one = runs.setdefault((other, name, at - there), {"a": other, "a_line": line, "b": name, "b_line": body[at][0], "lines": size, "last": at})
            if at != one["last"]:
                one["lines"] += at - one["last"] if at - one["last"] < size else 0
                one["last"] = at
    rows = sorted(runs.values(), key=lambda r: -r["lines"])[:top]
    return [{k: v for k, v in r.items() if k != "last"} for r in rows]


def shared_names(files, tests, top):
    """Constants set in two or more files, most files first. Either one fact with several owners, or one name for several facts.
    Shell is left out: there a capital name is mostly a variable from the environment."""
    where = collections.defaultdict(dict)
    for name, lines in files.items():
        if name in tests or name.rsplit(".", 1)[-1] in ("sh", "bash", "zsh"):
            continue
        for n, line in enumerate(lines, 1):
            hit = CONSTANT.match(line)
            if hit:
                where[hit[1]].setdefault(name, n)
    rows = [{"name": k, "files": [f"{f}:{n}" for f, n in v.items()]} for k, v in where.items() if len(v) > 1]
    return sorted(rows, key=lambda r: -len(r["files"]))[:top]


def show(r, block):
    read = r["folder_on"] if r["read"] == "HEAD" else r["read"]
    print(f"Read {read} at {r['sha']}, last commit {r['last_commit']}. Remote branches are as of the last fetch.")
    if r["folder_behind"]:
        print(f"NOTE  this folder is on {r['folder_on']}, {r['folder_behind']} commits behind {read}. Its files are old: work from a worktree on {read}.")
    busy = [t for t in r["worktrees"] if t["edits"]]
    print(f"\nAt work here: {len(r['busy_branches'])} branches with commits from the last 3 days that {read} has not, {len(busy)} worktrees with unsaved edits")
    for b in r["busy_branches"][:10]:
        print(f"{b['commits']:6} commits  {b['branch']}")
    for t in busy:
        print(f"{t['edits']:6} edits    {t['path']}  ({t['branch']})")
    left = r["left_out"]
    print(f"\n{r['files']} source files, {r['lines']} lines, {r['commits']} commits in {r['days']} days")
    if left:
        print(f"Left out as vendored, built or huge: {', '.join(left[:6])}{f' and {len(left) - 6} more' if len(left) > 6 else ''}")
    for title, rows in (("Big and always changing", r["hot"]), ("The same, tests", r["hot_tests"])):
        print(f"\n{title}\n lines  commits  'fix' in subject  file")
        for x in rows:
            print(f"{x['lines']:6}  {x['commits']:7}  {x['fixes']:16}  {x['file']}")
    print("\nChange together (4+ commits, over half of the quieter file's)\ncommits  share  files")
    for x in r["together"]:
        print(f"{x['commits']:7}  {x['share']:5.0%}  {x['a']}  +  {x['b']}")
    if not r["together"]:
        print(f"   none. {r['wide_commits']} of {r['commits']} commits touch over 12 files and say nothing about a pair")
    print("\nThe same constant set in several files\n files  name")
    for x in r["names"]:
        print(f"{len(x['files']):6}  {x['name']}  {'  '.join(x['files'][:4])}")
    print(f"\nIn two places ({block}+ lines)\n lines  where")
    for x in r["twice"]:
        print(f"{x['lines']:6}  {x['a']}:{x['a_line']}  =  {x['b']}:{x['b_line']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--at", metavar="REF", help="read this branch or commit, whatever the folder is on")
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
    under = a.under or (str(asked.relative_to(repo)) if asked != repo else None)
    if not ask(repo, "rev-parse", "--verify", "-q", "HEAD"):
        sys.exit("survey: no commits yet")
    at, behind = (a.at, 0) if a.at else newest(repo)
    files, left = sources(repo, at, under, a.skip)
    if not files:
        sys.exit(f"survey: no source files there at {at}" + (f"; left out: {', '.join(left[:8])}" if left else ""))
    trees, branches = company(repo, at, under)
    tests = tests_of(files, a.tests)
    commits = history(repo, at, a.days, files)
    counts, fixes = collections.Counter(), collections.Counter()
    for fix, touched in commits:
        for f in set(touched):
            counts[f] += 1
            fixes[f] += fix
    ranked = [f for f in sorted(files, key=lambda f: -len(files[f]) * counts[f]) if counts[f]]
    row = lambda f: {"file": f, "lines": len(files[f]), "commits": counts[f], "fixes": fixes[f]}
    result = {
        "repo": str(repo), "read": at, "sha": ask(repo, "rev-parse", "--short", at), "last_commit": ask(repo, "log", "-1", "--format=%cr", at),
        "folder_on": ask(repo, "branch", "--show-current") or "a detached commit", "folder_behind": behind, "worktrees": trees, "busy_branches": branches,
        "days": a.days, "files": len(files), "lines": sum(map(len, files.values())), "commits": len(commits), "left_out": left,
        "hot": [row(f) for f in ranked if f not in tests][:a.top],
        "hot_tests": [row(f) for f in ranked if f in tests][:max(3, a.top // 3)],
        "together": together(commits, counts, tests, a.top),
        "wide_commits": sum(1 for _fix, touched in commits if len(touched) > 12),
        "names": shared_names(files, tests, a.top),
        "twice": twice(files, a.block, a.top),
    }
    if a.json:
        print(json.dumps(result, indent=1))
    else:
        show(result, a.block)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Runs the right part of a project's tests: the core every time, what a change touches, two sets a week, or all of it.

A project lists its checks once, in tests/suites.json. Guide: ~/.claude/conventions/testing-guide.md

  suites.py list                 every check, its set, how long it took last, what it proves
  suites.py changed [--since REF]   core, and the checks whose files changed (default: since the last push)
  suites.py week                 core, and this week's two sets; the same set never runs two weeks in a row
  suites.py all                  everything, for a release
  suites.py run NAME...          only these
  suites.py breaks [NAME...]     break each listed promise in a copy and see that its check goes red
  suites.py new                  write a starter tests/suites.json

Common: --repo DIR (default: here), --dry (say what would run)
A red check runs once more by itself: green then means the Mac was busy, and it says so.
Exit 0 all green, 1 something is red, 2 the table cannot be read.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
import time

TIMES = os.environ.get("SUITES_LOG") or os.path.expanduser("~/.claude/logs/suites.jsonl")
STARTER = {
    "note": "One row a check. set: core runs every time; any other name is a set, two a week; full runs only for a release. "
            "when: files whose change calls for it. count: a pattern whose number must be above zero, so a run that checked nothing is red. "
            "alone: it needs the Mac to itself. breaks: a promise, the line that keeps it, the check that must notice, "
            "and in notices the name of the one test in it that must fail.",
    "suites": [{"name": "unit", "run": "echo '1 passed'", "set": "core", "when": ["src/**"], "count": "(\\d+) passed", "proves": "say what a green run means"}],
    "breaks": [],
}


def die(why):
    print("suites: " + why, file=sys.stderr)
    raise SystemExit(2)


def table(repo):
    path = os.path.join(repo, "tests/suites.json")
    try:
        with open(path) as f:
            t = json.load(f)
    except FileNotFoundError:
        die("no tests/suites.json in %s. Start one: suites.py new" % repo)
    except ValueError as e:
        die("%s does not parse: %s" % (path, e))
    for row in t["suites"]:
        missing = [k for k in ("name", "run", "set", "proves") if not row.get(k)]
        if missing:
            die("the row %s has no %s" % (row.get("name", "?"), " or ".join(missing)))
        if row["set"] not in ("core", "full") and not row.get("when"):
            die("%s names no files in `when`, so no change would ever run it" % row["name"])
    return t


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True).stdout


def changed_files(repo, since):
    base = since or git(repo, "rev-parse", "--abbrev-ref", "@{push}").strip() or "HEAD"
    names = git(repo, "diff", "--name-only", git(repo, "merge-base", base, "HEAD").strip() or base)
    return {n for n in (names + git(repo, "ls-files", "--others", "--full-name", "--exclude-standard")).splitlines() if n}


def touched(row, files):
    return any(fnmatch.fnmatch(f, g) for g in row.get("when", []) for f in files)


def this_week(rows, today):
    """Two of the sets, moving on each week, so with three or more no set comes back the next week."""
    sets = sorted({r["set"] for r in rows} - {"core", "full"})
    pairs = [sets[i:i + 2] for i in range(0, len(sets), 2)]
    return pairs[(today.toordinal() - 1) // 7 % len(pairs)] if pairs else []


def last_times(repo):
    out = {}
    try:
        with open(TIMES) as f:
            for line in f:
                r = json.loads(line)
                if r["repo"] == repo:
                    out[r["name"]] = r["seconds"]
    except (OSError, ValueError):
        pass
    return out


def one(row, repo, logs, tag=""):
    log, limit = os.path.join(logs, row["name"].replace("/", "-") + tag + ".log"), row.get("timeout", 1800)
    began = time.monotonic()
    with open(log, "w") as f:
        try:
            code = subprocess.run(["bash", "-c", row["run"]], cwd=repo, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=limit).returncode
        except subprocess.TimeoutExpired:
            code = None
    with open(log, errors="replace") as f:
        said = f.read()
    why = "stopped after %ds" % limit if code is None else "exit %d" % code if code else ""
    if not why and row.get("count") and not any(int(n) for n in re.findall(row["count"], said)):
        why = "it checked nothing"
    return {"row": row, "why": why, "seconds": round(time.monotonic() - began, 1), "log": log}


def tell(r, first=None):
    """One line on a check. `first` is its earlier red run, when this is the run by itself."""
    mark = "RED " if r["why"] else "BUSY" if first else "ok  "
    more = "  %s, log %s" % (r["why"], r["log"]) if r["why"] else "  red beside the others, green alone, log %s" % first["log"] if first else ""
    print("%s %-24s %6.1fs%s" % (mark, r["row"]["name"], r["seconds"], more), flush=True)


def run(rows, repo):
    logs = tempfile.mkdtemp(prefix="suites-")
    began, results = time.monotonic(), []
    with cf.ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 3)) as pool:
        for r in cf.as_completed([pool.submit(one, row, repo, logs) for row in rows if not row.get("alone")]):
            results.append(r.result())
            tell(results[-1])
    for row in [r for r in rows if r.get("alone")]:
        results.append(one(row, repo, logs))
        tell(results[-1])
    red = [i for i, r in enumerate(results) if r["why"]]
    # Many reds at once is a real fault, and running them all again only costs time.
    if len(rows) > 1 and len(red) <= 8:
        for i in red:
            first = results[i]
            results[i] = one(first["row"], repo, logs, "-alone")
            tell(results[i], first)
    os.makedirs(os.path.dirname(TIMES), exist_ok=True)
    with open(TIMES, "a") as f:
        for r in results:
            f.write(json.dumps({"at": time.strftime("%F %T"), "repo": repo, "name": r["row"]["name"], "seconds": r["seconds"], "red": r["why"]}) + "\n")
    bad = [r["row"]["name"] for r in results if r["why"]]
    print("%d of %d green in %ds%s" % (len(results) - len(bad), len(results), time.monotonic() - began, ", red: " + ", ".join(bad) if bad else ""))
    return 1 if bad else 0


def dirty(copy):
    return set(git(copy, "diff", "--name-only", "-z").split("\0")) - {""}


def lines(log):
    """What a run printed, without its numbers, since times and counts differ from run to run."""
    with open(log, errors="replace") as f:
        return {re.sub(r"\d+", "", line).strip() for line in f}


def verdict(b, row, clean, broken):
    """What a run on the broken line proves. A red proves the promise is watched only when the check really ran and its own test failed."""
    if broken["why"].startswith("stopped after"):
        return "HUNG"
    if not broken["why"]:
        return "MISSED"
    if b.get("notices"):
        said = {line for line in lines(broken["log"]) - lines(clean["log"]) if re.sub(r"\d+", "", b["notices"]) in line}
        return "seen" if said else "OTHER"
    with open(broken["log"], errors="replace") as f:
        ran = not row.get("count") or any(int(n) for n in re.findall(row["count"], f.read()))
    return "seen" if ran else "seen?"


SAYS = {"STALE": "its line is no longer once in {file}", "HUNG": "the check never ended, so nothing noticed it", "OTHER": "red, but not because of \"{notices}\"",
        "seen?": "red with nothing counted, as when it cannot start. Name the test that must fail in `notices`"}


def break_one(b, row, copy, home, logs, setup, clean, tag):
    """The word for what happens to the check when this promise's line is changed in the copy, and the log of that run."""
    path = os.path.join(copy, b["file"])
    with open(path) as f:
        whole = f.read()
    if whole.count(b["find"]) != 1:
        return "STALE", None
    with open(path, "w") as f:
        f.write(whole.replace(b["find"], b["replace"]))
    broken = one(row, home, logs, tag)
    with open(path, "w") as f:
        f.write(whole)
    # A check may have built committed files from the broken line. The next check must not read those.
    built = dirty(copy) - setup
    if built:
        git(copy, "checkout", "--", *built)
    return verdict(b, row, clean, broken), broken["log"]


def breaks(t, repo, names):
    """Each promise is broken in a copy of the last commit. Its check must be green before and red after."""
    todo = [b for b in t.get("breaks", []) if not names or b["name"] in names]
    if not todo:
        die("no breaks listed" + (" by that name" if names else ""))
    rows, copy, logs = {r["name"]: r for r in t["suites"]}, tempfile.mkdtemp(prefix="suites-breaks-"), tempfile.mkdtemp(prefix="suites-")
    git(repo, "worktree", "add", "--detach", copy, "HEAD")
    # A table may sit in a folder of its repo; the checks run from the same folder of the copy.
    home = os.path.join(copy, os.path.relpath(repo, git(repo, "rev-parse", "--show-toplevel").strip()))
    seen = 0
    try:
        if t.get("copy_setup"):
            subprocess.run(["bash", "-c", t["copy_setup"]], cwd=copy, stdout=subprocess.DEVNULL)
        setup = dirty(copy)
        for suite in dict.fromkeys(b["suite"] for b in todo):
            before = one(rows[suite], home, logs)
            if before["why"]:
                print("RED    %s fails in a clean copy (%s), so its breaks prove nothing. Log %s" % (suite, before["why"], before["log"]))
                continue
            for n, b in enumerate(b for b in todo if b["suite"] == suite):
                what, log = break_one(b, rows[suite], copy, home, logs, setup, before, "-broken-%d" % (n + 1))
                seen += what.startswith("seen")
                why = SAYS[what].format(**b) + (". Log %s" % log if log else "") if what in SAYS else ""
                print("%-6s %s%s" % (what, b["name"], ": " + why if why else ""), flush=True)
    finally:
        git(repo, "worktree", "remove", "--force", copy)
    print("%d of %d breaks noticed" % (seen, len(todo)))
    return 0 if seen == len(todo) else 1


def new(repo):
    path = os.path.join(repo, "tests/suites.json")
    if os.path.exists(path):
        die("%s is already there" % path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(json.dumps(STARTER, indent=1) + "\n")
    print(path)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=("list", "changed", "week", "all", "run", "breaks", "new"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--since")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    repo = os.path.realpath(a.repo)
    if a.verb == "new":
        return new(repo)
    t = table(repo)
    rows = t["suites"]
    if a.verb == "breaks":
        return breaks(t, repo, a.names)
    if a.verb == "changed":
        files = changed_files(repo, a.since)
        rows = [r for r in rows if r["set"] == "core" or touched(r, files)]
    elif a.verb == "week":
        sets = this_week(rows, dt.date.today())
        rows = [r for r in rows if r["set"] in ["core", *sets]]
        print("This week: " + ", ".join(["core", *sets]))
    elif a.verb == "run":
        unknown = set(a.names) - {r["name"] for r in rows}
        if unknown or not a.names:
            die("no check named %s. There are: %s" % (", ".join(sorted(unknown)) or "nothing", ", ".join(r["name"] for r in rows)))
        rows = [r for r in rows if r["name"] in a.names]
    if a.verb == "list" or a.dry:
        took = last_times(repo)
        for r in rows:
            print("%-24s %-14s %7s  %s" % (r["name"], r["set"], "%.0fs" % took[r["name"]] if r["name"] in took else "?", r["proves"]))
        return 0
    return run(rows, repo)


if __name__ == "__main__":
    sys.exit(main())

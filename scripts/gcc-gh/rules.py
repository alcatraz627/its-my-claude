#!/usr/bin/env python3
"""The git rules that were written down but had no check behind them. Each is a row in
checks.json and reads the tool call on stdin, as any PreToolUse hook does.

    rules.py destructive     a force push, hard reset, clean, branch delete, or closing a PR or issue
    rules.py budget          spending GitHub Actions minutes when the org's budget is nearly gone
    rules.py worktree        a new worktree in the Versable folder outside _wt/
    rules.py local-review    opening a versable-git pull request with no local review on record
    rules.py reach           raw gh used for something gcc-gh answers in one call (a pointer, never a refusal)

Every check refuses with a reason and leaves it to its row's level whether that holds the
call or only says so. Test: bash ~/.claude/scripts/gcc-gh/gcc-gh.test.sh
"""
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys

HOME = os.path.expanduser("~")
VERSABLE = os.environ.get("GCC_GH_VERSABLE", os.path.join(HOME, "Code", "Versable"))
BUDGET = os.environ.get("GCC_GH_BUDGET", os.path.join(VERSABLE, "slack-automation", "scripts", "actions-budget.sh"))
REVIEWS = os.environ.get("GCC_GH_REVIEWS", os.path.join(HOME, ".claude", "review-lane", "telemetry.jsonl"))
BUDGET_FLOOR = 20
REVIEW_HOURS = 24

START = r"(?:^|[;&|(\n]\s*)"
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
GIT = START + r"git(?:\s+-[Cc]\s+\S+)*\s+"
GH = START + r"(?:\S*/)?gh\b(?:\s+(?:-R|--repo)\s+\S+)?\s+"

DESTRUCTIVE = [
    (GIT + r"push\b[^;&|\n]*\s(?:--force(?:-with-lease)?\b|-f\b|\+\S+)", "a force push"),
    (GIT + r"reset\b[^;&|\n]*\s--hard\b", "a hard reset"),
    (GIT + r"clean\b[^;&|\n]*\s-[a-zA-Z]*f", "git clean"),
    (GIT + r"branch\b[^;&|\n]*\s-D\b", "a forced branch delete"),
    (GIT + r"update-ref\b[^;&|\n]*\s-d\b", "deleting a ref"),
    (GIT + r"filter-branch\b", "a history rewrite"),
    (GH + r"repo\s+delete\b", "deleting a repo"),
    (GH + r"(?:pr|issue)\s+close\b", "closing a pull request or issue"),
]


def refuse(text):
    print(text, file=sys.stderr)
    sys.exit(2)


def git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def in_versable_org(cwd):
    return bool(re.search(r"[:/]versable-git/", git(cwd, "remote", "get-url", "origin"), re.IGNORECASE))


def destructive(cmd, bare, _cwd, _inp):
    hits = [name for pattern, name in DESTRUCTIVE if re.search(pattern, bare)]
    if hits:
        refuse(f"This is {' and '.join(hits)}, which is hard to undo. The owner confirms each one, with its target named "
               "(rules/git.md). If they have not said yes to this one in this conversation, show them the exact "
               "command and what it will remove, and wait for the yes.")


def budget(_cmd, bare, cwd, _inp):
    spends = re.search(GIT + r"push\b", bare) or re.search(GH + r"(?:pr\s+create|workflow\s+run|run\s+rerun)\b", bare)
    if not spends or not in_versable_org(cwd) or not os.path.exists(BUDGET):
        return
    try:
        out = subprocess.run(["bash", BUDGET], capture_output=True, text=True, timeout=12).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    left = re.search(r"(\d+)% left", out)
    if left and int(left.group(1)) < BUDGET_FLOOR:
        refuse(f"The org's GitHub Actions budget is nearly gone: {out.strip()} This call starts runs on GitHub's "
               "machines. Hold it unless the owner wants the minutes spent, or the run is one that must happen.")


def worktree(cmd, bare, cwd, _inp):
    m = re.search(GIT + r"worktree\s+add\b([^;&|\n]*)", bare)
    if not m:
        return
    raw = re.search(GIT + r"worktree\s+add\b([^;&|\n]*)", cmd)
    try:
        words = shlex.split((raw or m).group(1))
    except ValueError:
        return
    path, skip = None, False
    for w in words:
        if skip:
            skip = False
        elif w in ("-b", "-B", "--reason", "--orphan"):
            skip = True
        elif not w.startswith("-"):
            path = w
            break
    if not path:
        return
    full = os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))
    home, lane = os.path.realpath(VERSABLE), os.path.realpath(os.path.join(VERSABLE, "_wt"))
    if full.startswith(home + os.sep) and not full.startswith(lane + os.sep):
        repo = os.path.basename(git(cwd, "rev-parse", "--show-toplevel") or cwd)
        refuse(f"New worktrees in the Versable folder go in {lane}/{repo}-<topic>, not {full} "
               "(Versable CLAUDE.md, Worktrees and git cleanup). Change the path and run it again.")


def local_review(cmd, bare, cwd, _inp):
    named_repo = re.search(r"(?:-R|--repo)[ =](\S+)", cmd)
    in_org = "versable-git/" in named_repo.group(1).lower() if named_repo else in_versable_org(cwd)
    if not re.search(GH + r"pr\s+create\b", bare) or not in_org:
        return
    # `--head` names the branch being opened, which need not be the one checked out here.
    named = re.search(r"(?:--head|-H)[ =](\S+)", cmd)
    if named:
        branch, head = named.group(1).strip("'\"").split(":")[-1], ""
    else:
        branch, head = git(cwd, "rev-parse", "--abbrev-ref", "HEAD"), git(cwd, "rev-parse", "--short=7", "HEAD")
    if not branch:
        return
    since = (dt.datetime.now() - dt.timedelta(hours=REVIEW_HOURS)).isoformat(timespec="seconds")
    try:
        with open(REVIEWS) as f:
            for row in f:
                try:
                    r = json.loads(row)
                except ValueError:
                    continue
                change = str(r.get("change") or "")
                if r.get("ts", "") >= since and (branch in change or (head and head in change)):
                    return
    except OSError:
        pass
    refuse(f"No local review of {branch} is on record from the last {REVIEW_HOURS} hours. Review the branch before "
           "it opens (rules/pr-nobot-noslack-codex-review.md): python3 ~/.claude/scripts/review-lane/review-lane.py pick "
           f"names the lane, and review-lane.py record --lane <lane> --change {branch} --found N --confirmed N "
           "--false-positive N puts it on record.")


STATE = os.environ.get("GCC_GH_STATE", os.path.join(HOME, ".claude", "state", "gcc-gh"))
# Raw gh calls that gcc-gh answers more fully, and what to run instead.
REACH = [
    ("ci", GH + r"(?:pr\s+checks|run\s+(?:view|list|watch))\b",
     "gcc-gh ci <pr> lists the failed checks with the end of each failed job's log, in one call."),
    ("status", GH + r"pr\s+view\b[^;&|\n]*(?:statusCheckRollup|reviewDecision|mergeStateStatus|mergeable|--comments)",
     "gcc-gh status <pr> gives one word for where the PR stands (CLEAR, FINDINGS_OPEN, NO_VERDICT and so on), "
     "with the review, checks and merge readings behind it. Say that word when you report on the PR."),
    ("deploy", GH + r"api\b[^;&|\n]*/deployments\b",
     "gcc-gh deploy <repo or pr> lists what is deployed and says whether a merged PR's commit is in it."),
]


def reach(_cmd, bare, _cwd, inp):
    """Point at gcc-gh, once per session for each kind of call. gh itself is never held."""
    sid = str(inp.get("session_id") or "")
    if not sid or re.search(r"\bgcc-gh\b", bare):
        return
    for name, pattern, text in REACH:
        if not re.search(pattern, bare):
            continue
        mark = os.path.join(STATE, "reach", f"{sid[:16]}-{name}")
        if os.path.exists(mark):
            return
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        open(mark, "w").close()
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
                          f"{text} This gh call still runs; the pointer is said once a session. Guide: ~/.claude/features/gcc-gh.md"}}))
        return


CHECKS = {"destructive": destructive, "budget": budget, "worktree": worktree, "local-review": local_review, "reach": reach}


def main(argv):
    if len(argv) != 1 or argv[0] not in CHECKS:
        print(__doc__.strip())
        return 2
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    if inp.get("tool_name") != "Bash":
        return 0
    cmd = (inp.get("tool_input") or {}).get("command") or ""
    cwd = inp.get("cwd") if os.path.isdir(inp.get("cwd") or "") else os.getcwd()
    CHECKS[argv[0]](cmd, QUOTED.sub('""', cmd), cwd, inp)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

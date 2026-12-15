#!/usr/bin/env python3
"""The git rules that were written down but had no check behind them. Each is a row in
checks.json and reads the tool call on stdin, as any PreToolUse hook does.

    rules.py destructive     a force push, hard reset, clean, branch delete, or closing a PR or issue
    rules.py budget          spending GitHub Actions minutes when the org's budget is nearly gone
    rules.py worktree        a new worktree in the Versable folder outside _wt/
    rules.py local-review    opening a versable-git pull request with no local review on record
    rules.py reach           raw gh used for something gcc-gh answers in one call (a pointer, never a refusal)
    rules.py wait            a Fable or Opus session holding its turn until a review or the checks finish
    rules.py package-tarball a commit that adds a package tarball, or points a dependency at one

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
# Every local review that ran, with the commit it read. A run that gave no answer does not count.
RUNS = os.environ.get("GCC_GH_REVIEW_RUNS", os.path.join(HOME, ".claude", "review-lane", "runs.jsonl"))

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
    if named:
        # The named branch may not be checked out here, or may exist only as its pushed copy.
        head = git(cwd, "rev-parse", "--verify", "--quiet", branch) or git(cwd, "rev-parse", "--verify", "--quiet", "origin/" + branch)
        head = head[:7]
    try:
        with open(RUNS) as f:
            for row in f:
                try:
                    r = json.loads(row)
                except ValueError:
                    continue
                if head and r.get("ts", "") >= since and r.get("outcome") == "ok" and str(r.get("head") or "").startswith(head):
                    return
    except OSError:
        pass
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
           "names the lane, and review-lane.py review --lane codex --range origin/main...HEAD runs it and puts this "
           f"commit on record. For a review run another way: review-lane.py record --lane codex --change {branch} "
           "--found N --confirmed N --false-positive N.")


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


# Calls that hold the turn until a review or the checks finish.
WAITS = re.compile(START + r"(?:\S*/)?(?:gcc-gh\s+review\b[^;&|\n]*\swait\b|gcc-gh\s+ci\b[^;&|\n]*\s--wait\b"
                   r"|gh\s+pr\s+checks\b[^;&|\n]*\s--watch\b|gh\s+run\s+watch\b)|\bpr-review-gate\.py\s+wait\b")
# Models whose minutes are too dear to spend waiting.
COSTLY = ("fable", "mythos", "opus")


def session_model(inp):
    """The model of the session making the call, read from the end of its transcript. Empty if it cannot be read."""
    try:
        with open(inp.get("transcript_path") or "", "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 400_000))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    for row in reversed(tail.splitlines()):
        if '"assistant"' not in row:
            continue
        try:
            model = (json.loads(row).get("message") or {}).get("model") or ""
        except (ValueError, AttributeError):
            continue
        if model and not model.startswith("<"):
            return model
    return ""


def wait(_cmd, bare, _cwd, inp):
    """A Fable or Opus session does not hold a turn waiting on a review or checks. A background call and a seat may."""
    if (inp.get("tool_input") or {}).get("run_in_background") or inp.get("agent_id") or not WAITS.search(bare):
        return
    model = session_model(inp)
    if any(name in model.lower() for name in COSTLY):
        refuse(f"This call holds the turn until the review or the checks finish, and this session runs on {model}. "
               "Start `gcc-gh watch <pr>` with run_in_background and carry on with other work, or end the turn; "
               "the harness wakes the session when it exits. Review rounds of small fixes go to one Sonnet seat "
               "(~/.claude/rules/contain-subagent-token-sprawl.md).")



# A dependency installed from a tarball in the repo, instead of from a registry.
FILE_TARBALL = re.compile(r'"file:[^"]*\.tgz"')


def package_tarball(cmd, bare, cwd, _inp):
    """A commit never adds a package tarball, nor a package.json that installs one (owner, 2026-12-04).

    Deleting a tarball is allowed: only added or changed files are read."""
    commit = re.search(START + r"git((?:\s+-[Cc]\s+\S+)*)\s+commit\b", cmd)
    if not commit or not re.search(GIT + r"commit\b", bare):
        return
    # The repo is the one `git -C <dir>` names, read from the raw command so a quoted path survives.
    for d in re.findall(r"-C\s+('[^']*'|\"[^\"]*\"|\S+)", commit.group(1)):
        cwd = os.path.join(cwd, os.path.expanduser(d.strip("'\"")))
    staged = git(cwd, "diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d").splitlines()
    if re.search(GIT + r"commit\b[^;&|\n]*\s(?:-a\b|--all\b|-[a-zA-Z]*a[a-zA-Z]*\b)", bare):
        staged += git(cwd, "diff", "--name-only", "--no-renames", "--diff-filter=d").splitlines()
    tarballs = sorted({f for f in staged if f.lower().endswith(".tgz")})
    pins = sorted({f for f in staged if os.path.basename(f) == "package.json"
                   and FILE_TARBALL.search(git(cwd, "show", f":{f}"))})
    if tarballs or pins:
        named = ", ".join(tarballs + [f"{p} (a file:...tgz dependency)" for p in pins])
        refuse(f"This commit adds a package tarball: {named}. Packages come from a registry, never from a tarball "
               "in the repo (owner, 2026-12-04). Publish the package and pin its version in package.json; for "
               "@versable-git/ui that is GitHub Packages, mirrored to Artifact Registry. Unstage the tarball "
               "(git restore --staged <file>) and add *.tgz to .gitignore.")


CHECKS = {"destructive": destructive, "budget": budget, "worktree": worktree, "local-review": local_review, "reach": reach,
          "wait": wait, "package-tarball": package_tarball}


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

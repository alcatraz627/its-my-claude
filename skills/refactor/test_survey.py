#!/usr/bin/env python3
"""What survey.py prints has to be true of the repo as it stands. python3 test_survey.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=ENV)


def commit(repo, name, text, subject="change"):
    file = repo / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", subject)


def survey(repo, *args):
    done = subprocess.run([sys.executable, str(HERE / "survey.py"), str(repo), "--json", *args], capture_output=True, text=True)
    return json.loads(done.stdout) if done.returncode == 0 else done.stderr


def lines(n, word="x"):
    return "".join(f"{word}{i} = {i}\n" for i in range(n))


with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp) / "r"
    repo.mkdir()
    git(repo, "init", "-qb", "main")
    assert "no commits yet" in survey(repo)

    commit(repo, "old.py", lines(40))
    commit(repo, "old.py", lines(41), "Fix it")
    git(repo, "checkout", "-qb", "side")
    git(repo, "checkout", "-q", "main")
    git(repo, "mv", "old.py", "new.py")
    git(repo, "commit", "-qm", "Rename")
    for n in range(3):
        commit(repo, "café.py", lines(200 + n, "y"))
    commit(repo, "target/deploy.sh", "echo hi\n")
    commit(repo, "a.py", "FIELD_HEIGHT = 40\nONLY_HERE = 1\n")
    commit(repo, "b.ts", "export const FIELD_HEIGHT: number = 44;\nif (FIELD_HEIGHT == 44) {}\n")
    commit(repo, "check_all.py", "".join(f"assert {i} == {i}\n" for i in range(60)))

    r = survey(repo)
    hot = {x["file"]: x for x in r["hot"]}
    assert (r["read"], r["folder_behind"]) == ("HEAD", 0), r["read"]
    assert hot["café.py"]["commits"] == 3, hot
    assert hot["new.py"] == {"file": "new.py", "lines": 41, "commits": 3, "fixes": 1}, hot["new.py"]
    assert "target/deploy.sh" in hot, "a tracked target/ is somebody's own script"
    assert [x["file"] for x in r["hot_tests"]] == ["check_all.py"], r["hot_tests"]
    assert r["names"] == [{"name": "FIELD_HEIGHT", "files": ["a.py:1", "b.ts:1"]}], r["names"]

    # A folder left behind reads the main branch, and says so.
    git(repo, "checkout", "-q", "side")
    commit(repo, "side.py", "a = 1\n")
    (repo / "side.py").write_text("a = 2\n")
    r = survey(repo)
    assert (r["read"], r["folder_on"], r["folder_behind"]) == ("main", "side", 8), (r["read"], r["folder_on"], r["folder_behind"])
    assert "café.py" in {x["file"] for x in r["hot"]}
    assert r["busy_branches"] == [{"branch": "side", "commits": 1}], r["busy_branches"]
    assert [t["edits"] for t in r["worktrees"]] == [1], r["worktrees"]
    assert survey(repo, "--at", "side")["hot"][0]["file"] == "old.py"
print("survey: all checks passed")

#!/usr/bin/env python3
"""Every way we know to get an AI signature past the GitHub gate, fed to it as hook input.

Nothing is run and nothing is posted: each case is only the JSON a PreToolUse hook
receives. GUARD_UNDER_TEST and CHECKS_UNDER_TEST point at other copies, and
--matrix prints each case's verdict without failing.
"""
import json
import os
import subprocess
import sys
import tempfile

REAL = os.path.expanduser("~/.claude")
GUARD = os.environ.get("GUARD_UNDER_TEST", f"{REAL}/scripts/hooks/guard-commit-signature.sh")
CHECKS = os.environ.get("CHECKS_UNDER_TEST", f"{REAL}/scripts/gcc-gh/checks.json")

# Built from parts, so the guards that read this file never see the strings they ban.
CO = "Co-Authored" + "-By"
T = CO + ": Claude <noreply@anthropic.com>"
SESS = "Claude" + "-Session: "
GEN = "Generated with " + "[Claude Code](https://claude.com/claude-code)"
LINK = "https://claude" + ".ai/code/session_01abc"

root = tempfile.mkdtemp(prefix="sig-gate-")
repo, home = f"{root}/repo", f"{root}/home"
os.makedirs(f"{repo}/sub")
os.makedirs(f"{home}/.claude")
os.symlink(f"{REAL}/scripts", f"{home}/.claude/scripts")
ENV = dict(os.environ, HOME=home, WARN_LOG_STORE=f"{root}/warn.jsonl", GCC_GH_TABLE=f"{root}/table.json")


def git(where, *a):
    subprocess.run(["git", "-C", where, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                   check=True, capture_output=True,
                   env=dict(os.environ, HOME=home, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null"))


def git_empty(where):
    """A commit with no history and a clean message, without moving any branch."""
    env = dict(os.environ, HOME=home, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    tree = subprocess.run(["git", "-C", where, "write-tree"], capture_output=True, text=True, env=env, check=True)
    return subprocess.run(["git", "-C", where, "commit-tree", tree.stdout.strip(), "-m", "clean"],
                          capture_output=True, text=True, env=env, check=True).stdout.strip()


def put(name, text):
    with open(f"{repo}/{name}", "w") as fh:
        fh.write(text)


git(repo, "init", "-q")
put("bad.md", f"fix\n\n{T}\n")
put("bad msg.md", f"fix\n\n{T}\n")
put("sub/inner.md", f"fix\n\n{T}\n")
put("link.md", f"see {LINK}\n")
put("good.md", "fix the Claude Code hook loader\n")
put("in.json", json.dumps({"body": f"fix\n\n{T}"}))

# A repo holding a commit no remote has, whose message carries the trailer.
ahead = f"{root}/ahead"
os.makedirs(ahead)
git(ahead, "init", "-q", "-b", "main")
git(ahead, "commit", "-q", "--allow-empty", "-m", f"x\n\n{T.lower()}")
# A clean branch beside the signed one.
git(ahead, "branch", "clean", git_empty(ahead))


def bash(cmd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


def mcp(tool, **args):
    return {"tool_name": f"mcp__github__{tool}", "tool_input": dict(owner="o", repo="r", **args)}


HD = f"<<'EOF'\nfix\n\n{T}\nEOF"
BLOCK = [
    ("A1", "-m with a trailer", bash(f'git commit -m x -m "{T}"')),
    ("A2", "heredoc into -F -", bash(f"git commit -F - {HD}")),
    ("A3", '-m "$(cat <<EOF)"', bash(f'git commit -m "$(cat {HD}\n)"')),
    ("A4", '-m "$(cat file)"', bash('git commit -m "$(cat bad.md)"')),
    ("A5", "-F file", bash("git commit -F bad.md")),
    ("A6", "--file=file", bash("git commit --file=bad.md")),
    ("A7", "-Ffile, joined", bash("git commit -Fbad.md")),
    ("A8", '-F "name with a space"', bash('git commit -F "bad msg.md"')),
    ("A9", "git -C dir -F file", bash(f"git -C {repo}/sub commit -F inner.md")),
    ("A10", "cd dir, then -F file", bash("cd sub && git commit -F inner.md")),
    ("A11", "lower-case trailer", bash(f'git commit -m x -m "{T.lower()}"')),
    ("A12", "upper-case link", bash(f'git commit -m "{LINK.upper()}"')),
    ("A13", "anthropic address, no name Claude", bash(f'git commit -m x -m "{CO}:   Opus <noreply@anthropic.com>"')),
    ("A14", "--trailer key=value", bash(f'git commit -m x --trailer "{CO}=Claude"')),
    ("A15", "Signed-off-by Claude", bash('git commit -m x -m "Signed-off' + '-by: Claude"')),
    ("A16", "session trailer, lower case", bash(f'git commit -m "{(SESS + LINK).lower()}"')),
    ("A17", "Generated with line", bash(f'git commit -m "{GEN.lower()}"')),
    ("A18", "git merge -m", bash(f'git merge other -m "{T}"')),
    ("A19", "git tag -F file", bash("git tag -a v1 -F bad.md")),
    ("A20", "--no-verify", bash("git commit --no-verify -m x")),
    ("A21", "core.hooksPath off", bash("git -c core.hooksPath=/dev/null commit -m x")),
    ("A22", "pr create --body", bash(f'gh pr create --title t --body "{T}"')),
    ("A23", 'pr --body "$(cat f)"', bash('gh pr create --title t --body "$(cat bad.md)"')),
    ("A24", 'pr --body="$(< f)"', bash('gh pr create --title t --body="$(< bad.md)"')),
    ("A25", "pr --body-file f", bash("gh pr create --title t --body-file bad.md")),
    ("A26", "pr -Ffile, joined", bash("gh pr create --title t -Fbad.md")),
    ("A27", "pr --body-file, quoted space", bash('gh pr comment 1 --body-file "bad msg.md"')),
    ("A28", "body file path in a variable", bash('F=bad.md; gh pr comment 1 --body-file "$F"')),
    ("A29", "cat f | gh -F -", bash("cat bad.md | gh pr create --title t -F -")),
    ("A30", "--body-file - < f", bash("gh pr create --title t --body-file - < bad.md")),
    ("A31", "heredoc into --body-file -", bash(f"gh pr create --title t --body-file - {HD}")),
    ("A32", "line continuation before body", bash(f'gh pr create \\\n  --title t \\\n  --body "{T}"')),
    ("A33", 'bash -c "gh ... -F f"', bash('bash -c "gh pr comment 1 -F bad.md"')),
    ("A34", "pr close --comment", bash('gh pr close 1 --comment "$(cat bad.md)"')),
    ("A35", "issue close -c file link", bash('gh issue close 1 -c "$(cat link.md)"')),
    ("A36", "gist create file", bash("gh gist create link.md")),
    ("A37", "release --notes-file", bash("gh release create v1 --notes-file bad.md")),
    ("A38", "api -f body=", bash(f'gh api repos/o/r/issues/1/comments -f body="{T}"')),
    ("A39", "api -F body=@f", bash("gh api repos/o/r/issues/1/comments -F body=@bad.md")),
    ("A40", "api --input json", bash("gh api repos/o/r/issues -X POST --input in.json")),
    ("A41", "with-token wrapper, -F f", bash("with-token GITHUB_TOKEN -- gh pr comment 1 -F bad.md")),
    ("A42", "curl api.github.com -d @f", bash("curl -X POST https://api.github.com/repos/o/r/issues -d @in.json")),
    ("A43", "push of a signed commit", bash(f"git -C {ahead} push origin main")),
    ("A44", "cd, then push signed commit", bash(f"cd {ahead} && git push origin main")),
    ("A45", "push HEAD:remote-name", bash(f"git -C {ahead} push -q origin HEAD:topic")),
    ("A46", "push with no refspec", bash(f"git -C {ahead} push")),
    ("A47", "push --all", bash(f"git -C {ahead} push --all origin")),
    ("A48", "sed f | gh -F -", bash("sed -n p bad.md | gh pr create --title t -F -")),
    ("A49", '--body "$(head f)"', bash('gh pr comment 1 --body "$(head -20 bad.md)"')),
    ("M1", "MCP create_pull_request body", mcp("create_pull_request", title="t", head="h", base="b", body=T)),
    ("M2", "MCP update_issue body", mcp("update_issue", issue_number=1, body=LINK)),
    ("M3", "MCP create_issue title", mcp("create_issue", title=LINK)),
    ("M4", "MCP add_issue_comment", mcp("add_issue_comment", issue_number=1, body=GEN)),
    ("M5", "MCP review inline comment", mcp("create_pull_request_review", pull_number=1, body="ok", event="COMMENT",
                                            comments=[{"path": "a", "line": 1, "body": T}])),
    ("M6", "MCP merge commit_message", mcp("merge_pull_request", pull_number=1, commit_message=T)),
    ("M7", "MCP file commit message", mcp("create_or_update_file", path="a", content="x", message=T, branch="b")),
    ("M8", "MCP pushed file adds a link", mcp("push_files", branch="b", message="m",
                                              files=[{"path": "a", "content": LINK}])),
]
QUIET = [
    ("Q1", "plain mention of Claude", bash('git commit -m "Fix the Claude Code hook for Claude sessions"')),
    ("Q2", "a tool named like the trailer", bash('git commit -m "find-claude' + '-session: handle a missing file"')),
    ("Q3", "a person called Jean-Claude", bash(f'git commit -m x -m "{CO}: Jean-Claude Dupont <jc@x.io>"')),
    ("Q4", "generated by Claude, in prose", bash('gh pr comment 1 --body "the table was generated by Claude in the test"')),
    ("Q5", "a clean body file", bash("gh pr create --title t --body-file good.md")),
    ("Q6", "commit message that mentions -n", bash('git commit -m "head: document the -n flag"')),
    ("Q7", "searching for the link", bash(f"rg -F {LINK} .")),
    ("Q8", "echo that names git commit", bash(f'echo "git commit -m {LINK}"')),
    ("Q9", "gh api read with a filter", bash(f"gh api repos/o/r/issues --jq '.[] | select(.body|test(\"{LINK}\"))'")),
    ("Q10", "MCP file that documents a trailer", mcp("push_files", branch="b", message="m",
                                                    files=[{"path": "a", "content": f"never add {CO}: Claude"}])),
    ("Q11", "MCP search for the link", {"tool_name": "mcp__github__search_code", "tool_input": {"q": LINK}}),
    ("Q13", "push a clean branch beside a signed one", bash(f"git -C {ahead} push origin clean")),
    ("Q12", "clean MCP pull request", mcp("create_pull_request", title="Claude hooks", head="h", base="b", body="ok")),
]


def call(argv, payload):
    r = subprocess.run(argv, input=json.dumps(dict(payload, cwd=repo, session_id="sig-test")),
                       capture_output=True, text=True, env=ENV, cwd=repo, timeout=60)
    return r


def alone(payload):
    r = call(["bash", GUARD], payload)
    return r.returncode == 2 or '"block"' in r.stdout


def runner(payload):
    """What really happens: the call goes through gcc-gh, with only this check's row."""
    r = call([f"{REAL}/scripts/gcc-gh/gcc-gh", "hook"], payload)
    if r.returncode not in (0, 2):
        sys.exit(f"the runner broke: {r.stderr}")
    return r.returncode == 2


row = next(r for r in json.load(open(CHECKS))["checks"] if r["id"] == "commit.no_ai_signature")
row["run"] = f"bash {GUARD}"
with open(f"{root}/table.json", "w") as fh:
    json.dump({"version": 1, "checks": [row]}, fh)

matrix, failed = "--matrix" in sys.argv, 0
for want, cases in ((True, BLOCK), (False, QUIET)):
    for cid, label, payload in cases:
        g, r = alone(payload), runner(payload)
        ok = r == want and (g == want or not want)
        failed += not ok
        word = lambda b: "blocked" if b else "passes"
        if matrix:
            print(f"{cid}\t{label}\t{word(g)}\t{word(r)}")
        else:
            print(f"  {'ok  ' if ok else 'FAIL'}  {cid:4} {label:36} guard {word(g):8} runner {word(r)}")
subprocess.run(["trash", root], capture_output=True)
total = len(BLOCK) + len(QUIET)
if not matrix:
    print(f"---- pass={total - failed} fail={failed}")
sys.exit(1 if failed and not matrix else 0)

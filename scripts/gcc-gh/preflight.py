"""Run a pull request's CI checks on this Mac before pushing, so a red check costs a minute and not a CI round.

It reads the repo's GitHub workflows that run on a pull request or a push, keeps the steps that
are checks a Mac can run as they are (tests, type checks, lint, builds), and runs them in order
from the repo, stopping at the first that fails. Installs, audits, deploys and anything that
needs CI's own variables are listed as skipped, with the reason.

Used by `gcc-gh preflight`; the tests are in gcc-gh.test.sh.
"""
import json
import os
import re
import shlex
import subprocess
import time

TRIGGERS = {"pull_request", "pull_request_target", "push"}
# The first word of a step this knows how to run locally, and, for package managers, the
# subcommands that check rather than install or publish.
RUNNERS = {"npx", "node", "python", "python3", "pytest", "ruff", "mypy", "go", "cargo", "make", "swift",
           "bash", "sh", "tsc", "eslint", "prettier", "deno", "vitest", "jest", "shellcheck"}
PKG = {"npm", "pnpm", "yarn", "bun", "uv"}
PKG_CHECK = {"run", "test", "run-script", "exec", "x", "lint", "typecheck", "build", "check"}
INSTALL = re.compile(r"^(npm|pnpm|yarn|bun) (ci|install|i|add)\b|^(pip3?|uv pip|uv) (install|sync)\b|"
                     r"^(brew|apt|apt-get|sudo|corepack)\b")
# Whole words of a command that reach past the repo. Matched against the command's words, so a
# file named deploy-proof.test.cjs is not a deploy.
OUTSIDE = {"audit", "publish", "deploy", "release", "docker", "gcloud", "gh", "curl", "wget", "aws", "ssh", "scp"}
CI_ONLY = re.compile(r"\$\{\{|\$\{?(GITHUB|RUNNER)_")
STEP_LIMIT_S = float(os.environ.get("GCC_GH_PREFLIGHT_STEP_S", 900))


def workflows(top):
    """Each workflow file under .github/workflows, read as JSON through yq. An unreadable one is named."""
    d = os.path.join(top, ".github", "workflows")
    found, broken = [], []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not name.endswith((".yml", ".yaml")):
            continue
        r = subprocess.run(["yq", "-o=json", ".", os.path.join(d, name)], capture_output=True, text=True)
        try:
            found.append((name, json.loads(r.stdout)))
        except ValueError:
            broken.append(name)
    return found, broken


def triggered(wf):
    """True when the workflow runs on a pull request or a push, in any of the three ways `on:` is written."""
    on = wf.get("on", wf.get("true"))
    if isinstance(on, str):
        on = [on]
    return bool(set(on or []) & TRIGGERS)


def verdict(cmd):
    """Why a step's command is not run here, or None when it is a check this Mac can run."""
    lines = [l for l in cmd.strip().splitlines() if l.strip() and not l.strip().startswith("#")]
    if len(lines) != 1:
        return "several lines; run them by hand if they matter"
    line = lines[0].strip()
    if CI_ONLY.search(line):
        return "needs CI's own variables"
    if INSTALL.search(line):
        return "an install; this Mac keeps its own"
    try:
        words = shlex.split(line)
    except ValueError:
        return "cannot be read as one command"
    if set(words) & OUTSIDE:
        return "reaches outside the repo"
    first = words[0] if words else ""
    if first in PKG:
        return None if len(words) > 1 and words[1] in PKG_CHECK else f"a {first} command that is not a check"
    return None if first in RUNNERS else f"'{first}' is not a check this knows"


def steps(top):
    """Every run step of the repo's pull-request workflows: its command, folder, where it came from, and the verdict."""
    found, broken = workflows(top)
    out = []
    for name, wf in found:
        if not isinstance(wf, dict) or not triggered(wf):
            continue
        for job_id, job in (wf.get("jobs") or {}).items():
            base = ((job.get("defaults") or {}).get("run") or {}).get("working-directory") or "."
            job_secret = "secrets." in json.dumps(job.get("env") or {})
            for s in job.get("steps") or []:
                if "run" not in s:
                    continue
                folder = s.get("working-directory") or base
                secret = job_secret or "secrets." in json.dumps(s.get("env") or {})
                out.append({"cmd": str(s["run"]).strip(), "dir": folder, "from": f"{name} > {job_id}",
                            "skip": "needs CI's secrets" if secret else verdict(str(s["run"]))})
    return out, broken


def run(top, plan, log):
    """Run the plan's checks in order, stopping at the first failure. Returns each result."""
    results = []
    for p in plan:
        if p["skip"]:
            continue
        started = time.time()
        try:
            r = subprocess.run(["bash", "-c", p["cmd"]], cwd=os.path.join(top, p["dir"]), capture_output=True,
                               text=True, timeout=STEP_LIMIT_S)
            code, text = r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            code, text = 124, f"stopped after {int(STEP_LIMIT_S)} s"
        with open(log, "a") as f:
            f.write(f"$ {p['cmd']}   ({p['from']}, in {p['dir']})\n{text}\n")
        results.append(dict(p, code=code, secs=round(time.time() - started), tail=text.strip().splitlines()[-15:]))
        if code != 0:
            break
    return results

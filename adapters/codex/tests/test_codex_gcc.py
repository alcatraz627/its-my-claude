"""Behavioral canaries for the `codex-gcc` launcher and the Codex usage gate.

Real `codex` is never called: a stub on PATH prints its argv and stdin, and
answers the app-server rate-limit call the way the gate expects. HOME is a temp
dir holding only the scripts the launcher reads, so the owner's mute file and
policy store cannot change a result.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "bin"
REAL_CLAUDE = Path.home() / ".claude"

STUB = r'''#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv[1:]
if a[:1] == ["app-server"]:
    mode = os.environ.get("STUB_APP", "ok")
    if mode == "hang":
        time.sleep(30)
    if mode == "fail":
        sys.stderr.write("error: unexpected argument '--listen' found\n")
        sys.exit(2)
    for line in sys.stdin:
        msg = json.loads(line)
        if msg.get("id") == 1:
            print(json.dumps({"id": 1, "result": {"rateLimits": {"primary": {"usedPercent": 10, "windowDurationMins": 10080}}}}), flush=True)
            break
    sys.exit(0)
for x in a:
    print("ARG<%s>" % x)
print("STDIN<%s>" % sys.stdin.read().strip())
'''


class Env(unittest.TestCase):
    """Temp HOME, stub codex and helpers shared by the launcher and gate tests."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        t = Path(self.temp.name)
        self.home = t / "home"
        (self.home / ".claude/policy").mkdir(parents=True)
        (self.home / ".claude/scripts").symlink_to(REAL_CLAUDE / "scripts")
        (self.home / ".claude/adapters").symlink_to(REAL_CLAUDE / "adapters")
        (self.home / ".claude/policy/registry.json").write_bytes((REAL_CLAUDE / "policy/registry.json").read_bytes())
        stub_dir = t / "stub"
        stub_dir.mkdir()
        (stub_dir / "codex").write_text(STUB)
        (stub_dir / "codex").chmod(0o755)
        self.env = {
            "PATH": f"{stub_dir}:/usr/bin:/bin:/opt/homebrew/bin",
            "HOME": str(self.home),
            "TMPDIR": str(t),
            "CODEX_GATE_CACHE": str(t / "limits.json"),
            "CODEX_GATE_PCT": "75",
            "CODEX_GATE_TIMEOUT_S": "20",
        }
        self.cache = t / "limits.json"
        self.t = t

    def warm_cache(self, used=10):
        self.cache.write_text(json.dumps({"rateLimits": {"primary": {"usedPercent": used, "windowDurationMins": 10080}}}))

    def run_gcc(self, *args, extra_env=None, stdin=""):
        env = dict(self.env, **(extra_env or {}))
        return subprocess.run([str(BIN / "codex-gcc"), *args], capture_output=True, text=True, env=env, input=stdin, timeout=60)

    def argv(self, result):
        return [l[4:-1] for l in result.stdout.splitlines() if l.startswith("ARG<")]

    def stdin_seen(self, result):
        return next(l[6:-1] for l in result.stdout.splitlines() if l.startswith("STDIN<"))

    def committed_brief(self):
        repo = self.t / "repo"
        repo.mkdir()
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        brief = repo / "brief.md"
        brief.write_text("# brief\n")
        subprocess.run([*git, "add", "brief.md"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "brief"], check=True)
        return brief


class Launcher(Env):
    def test_flags_after_the_prompt_reach_codex_as_flags(self):
        self.warm_cache()
        brief = self.committed_brief()
        r = self.run_gcc("exec", "--brief", str(brief), "do the task", "--json", "-o", "out.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.argv(r), ["exec", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
                                        "--sandbox", "workspace-write", "do the task", "--json", "-o", "out.md"])
        self.assertIn(str(brief), self.stdin_seen(r))

    def test_callers_sandbox_is_the_only_sandbox_flag(self):
        self.warm_cache()
        for given in (["-s", "read-only"], ["--sandbox", "read-only"], ["--sandbox=read-only"]):
            r = self.run_gcc("exec", "--no-brief", *given, "task")
            argv = self.argv(r)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("workspace-write", argv)
            self.assertEqual(sum(1 for x in argv if x in ("-s", "--sandbox") or x.startswith("--sandbox=")), 1, argv)

    def test_subcommands_and_unknown_flags_pass_through_in_order(self):
        self.warm_cache()
        r = self.run_gcc("exec", "--no-brief", "-s", "read-only", "review", "--base", "main", "--zzz-future", "x")
        self.assertEqual(self.argv(r), ["exec", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
                                        "-s", "read-only", "review", "--base", "main", "--zzz-future", "x"])

    def test_review_shortcut_is_gated_and_read_only(self):
        self.warm_cache()
        r = self.run_gcc("review", "--uncommitted")
        self.assertEqual(self.argv(r), ["exec", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
                                        "-s", "read-only", "review", "--uncommitted"])

    def test_dash_inside_a_prompt_does_not_open_stdin_but_a_lone_dash_does(self):
        self.warm_cache()
        r = self.run_gcc("exec", "--no-brief", "fix a - b", stdin="piped")
        self.assertEqual(self.stdin_seen(r), "")
        r = self.run_gcc("exec", "--no-brief", "-", stdin="piped task")
        self.assertEqual(self.stdin_seen(r), "piped task")

    def test_bad_invocations_fail_loudly(self):
        self.warm_cache()
        r = self.run_gcc("exec", "task")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--brief", r.stderr)
        r = self.run_gcc("exec", "--brief")
        self.assertEqual((r.returncode, "needs a path" in r.stderr), (2, True))
        r = self.run_gcc("exec", "--no-brief", "--dangerously-bypass-approvals-and-sandbox", "task")
        self.assertEqual((r.returncode, "refusing" in r.stderr), (2, True))
        untracked = self.t / "loose.md"
        untracked.write_text("x")
        r = self.run_gcc("exec", "--brief", str(untracked), "task")
        self.assertEqual(r.returncode, 2)

    def test_gated_unknown_and_crashed_gate_are_each_said_out_loud(self):
        self.warm_cache(used=90)
        r = self.run_gcc("exec", "--no-brief", "task")
        self.assertEqual(r.returncode, 75)
        self.assertIn("refused by the Codex usage gate: primary=90%", r.stderr)
        self.cache.unlink()
        r = self.run_gcc("exec", "--no-brief", "task", extra_env={"STUB_APP": "fail"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("[usage gate WARN] UNKNOWN", r.stderr)
        self.assertIn("unexpected argument '--listen'", r.stderr)
        self.cache.write_text("[]")
        r = self.run_gcc("exec", "--no-brief", "task")
        self.assertEqual(r.returncode, 75)
        self.assertIn("gate crashed", r.stderr)
        self.assertIn("AttributeError", r.stderr)


class GccWritePath(Env):
    """`gcc add` verbs keep the seat's attribution tags whatever tags the caller passes."""

    def queued_argv(self, *args, sid="0123456789abcdef"):
        outbox = self.t / "outbox"
        env = dict(self.env, GCC_FORCE_QUEUE="1", CODEX_GCC_OUTBOX=str(outbox), CODEX_THREAD_ID=sid)
        if not sid:
            env.pop("CODEX_THREAD_ID")
        r = subprocess.run([str(BIN / "gcc"), *args], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = (outbox / f"{sid or 'unknown'}.jsonl").read_text().splitlines()
        return json.loads(lines[-1])["argv"], r.stderr

    def tags_of(self, argv):
        return argv[argv.index("--tags") + 1].split()

    def test_caller_tags_are_kept_and_attribution_is_added(self):
        for verb in ("propose", "atone", "affirm"):
            argv, _ = self.queued_argv(verb, "add", "--tags", "alpha beta", "text")
            self.assertEqual(self.tags_of(argv), ["alpha", "beta", "src:codex", "codex:01234567"], verb)
            self.assertEqual(argv.count("--tags"), 1, verb)

    def test_equals_form_is_rewritten_and_no_tags_still_gets_attribution(self):
        argv, _ = self.queued_argv("atone", "add", "--tags=alpha", "text")
        self.assertEqual(self.tags_of(argv), ["alpha", "src:codex", "codex:01234567"])
        self.assertFalse([a for a in argv if a.startswith("--tags=")])
        argv, _ = self.queued_argv("affirm", "add", "text")
        self.assertEqual(self.tags_of(argv), ["src:codex", "codex:01234567"])

    def test_a_missing_session_id_is_said_and_never_makes_an_empty_tag(self):
        argv, err = self.queued_argv("propose", "add", "text", sid="")
        self.assertIn("no CODEX_THREAD_ID", err)
        self.assertEqual(self.tags_of(argv), ["src:codex"])


class UsageGate(Env):
    def gate(self, *args, extra_env=None):
        env = dict(self.env, **(extra_env or {}))
        return subprocess.run([sys.executable, str(BIN / "codex-usage-gate.py"), *args], capture_output=True, text=True, env=env, timeout=60)

    def test_a_silent_app_server_times_out_instead_of_hanging(self):
        start = time.time()
        r = self.gate("--fresh", extra_env={"STUB_APP": "hang", "CODEX_GATE_TIMEOUT_S": "1"})
        self.assertLess(time.time() - start, 10)
        self.assertEqual(r.returncode, 0)
        self.assertIn("UNKNOWN", r.stdout)
        self.assertIn("TimeoutError", r.stdout)

    def test_app_server_stderr_reaches_the_verdict(self):
        r = self.gate("--fresh", extra_env={"STUB_APP": "fail"})
        self.assertIn("unexpected argument '--listen'", r.stdout)

    def test_a_cache_that_cannot_be_written_keeps_the_live_reading(self):
        r = self.gate("--fresh", extra_env={"CODEX_GATE_CACHE": "/dev/null/x/limits.json"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("primary=10%", r.stdout)
        self.assertIn("cache not written", r.stderr)

    def test_a_zero_threshold_is_a_value_not_unset(self):
        self.warm_cache(used=10)
        r = self.gate(extra_env={"CODEX_GATE_PCT": "0", "CODEX_GATE_MAX_AGE_S": "999999"})
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("GATED"))


if __name__ == "__main__":
    unittest.main()

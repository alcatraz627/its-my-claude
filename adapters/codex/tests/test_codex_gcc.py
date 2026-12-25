"""Behavioral canaries for the `codex-gcc` launcher, the Codex usage gate, the gcc write path and the setup map.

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
        if msg.get("id") == 1 and mode == "rpcerror":
            print(json.dumps({"id": 1, "error": {"code": 401, "message": "not signed in"}}), flush=True)
            break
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
    def seats_used(self, folder, count):
        """A stand-in adapter root whose ledger says FOLDER started COUNT seats today."""
        root = self.t / "root"
        (root / "state").mkdir(parents=True, exist_ok=True)
        rows = [json.dumps({"sid": "s%d" % n, "project": str(folder)}) for n in range(count)]
        (root / "state" / time.strftime("dispatch-%Y-%m-%d.jsonl")).write_text("\n".join(rows) + "\n")
        return root

    def test_a_used_up_seat_cap_refuses_before_codex_starts_and_says_why(self):
        self.warm_cache()
        work = (self.t / "plain").resolve()
        work.mkdir()
        env = {"CODEX_GCC_ROOT": str(self.seats_used(work, 12))}
        r = self.run_gcc("exec", "--no-brief", "-C", str(work), "task", extra_env=env)
        self.assertEqual((r.returncode, r.stdout), (75, ""))
        self.assertIn("12 seats already dispatched today", r.stderr)
        # The owner's own number for a folder also covers what lies inside it.
        (self.t / "root/seat-caps.json").write_text(json.dumps({"projects": {str(work.parent): 13}}))
        r = self.run_gcc("exec", "--no-brief", "-C", str(work), "task", extra_env=env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_short_model_name_becomes_the_newest_full_one_and_an_unknown_one_is_refused(self):
        self.warm_cache()
        home = self.t / "codex-home"
        home.mkdir()
        (home / "models_cache.json").write_text(json.dumps({"models": [{"slug": s} for s in ("gpt-6-sol", "gpt-6.10-sol", "gpt-6.2-sol")]}))
        env = {"CODEX_HOME": str(home)}
        self.assertIn("gpt-6.10-sol", self.argv(self.run_gcc("exec", "--no-brief", "--model", "sol", "task", extra_env=env)))
        self.assertIn("gpt-7-new", self.argv(self.run_gcc("exec", "--no-brief", "-m", "gpt-7-new", "task", extra_env=env)))
        r = self.run_gcc("exec", "--no-brief", "--model", "soul", "task", extra_env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no Codex model called soul", r.stderr)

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

    def test_full_access_sandbox_needs_the_explicit_flag(self):
        self.warm_cache()
        spellings = (["-s", "danger-full-access"], ["--sandbox", "danger-full-access"], ["--sandbox=danger-full-access"],
                     ["-sdanger-full-access"], ["-c", 'sandbox_mode="danger-full-access"'], ["--config=sandbox_mode=danger-full-access"])
        for given in spellings:
            r = self.run_gcc("exec", "--no-brief", *given, "task")
            self.assertEqual(r.returncode, 2, given)
            self.assertIn("--allow-full-access", r.stderr, given)
            self.assertEqual(self.argv(r), [], given)
        r = self.run_gcc("exec", "--no-brief", "--allow-full-access", "-s", "danger-full-access", "task")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.argv(r), ["exec", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
                                        "-s", "danger-full-access", "task"])
        r = self.run_gcc("exec", "--no-brief", "-c", "model_reasoning_effort=high", "-s", "read-only", "task")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_lone_dash_after_double_dash_still_reads_the_prompt_from_stdin(self):
        self.warm_cache()
        r = self.run_gcc("exec", "--no-brief", "--", "-", stdin="piped task")
        self.assertEqual(self.stdin_seen(r), "piped task")
        self.assertEqual(self.argv(r)[-2:], ["--", "-"])
        r = self.run_gcc("exec", "--no-brief", "--", "fix a - b", stdin="piped")
        self.assertEqual(self.stdin_seen(r), "")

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

    def test_a_tags_looking_value_of_another_option_is_not_an_option(self):
        argv, _ = self.queued_argv("propose", "add", "--title", "Document option", "--body", "--tags=foo", "--tags", "alpha")
        self.assertEqual(argv[argv.index("--body") + 1], "--tags=foo")
        self.assertEqual(argv.count("--tags"), 1)
        self.assertEqual(self.tags_of(argv), ["alpha", "src:codex", "codex:01234567"])
        argv, _ = self.queued_argv("propose", "add", "--allow-duplicate", "--tags", "alpha", "--body", "text")
        self.assertEqual(self.tags_of(argv), ["alpha", "src:codex", "codex:01234567"])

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
        self.assertIn("cache not written", r.stdout)

    def test_a_warning_never_trails_a_gated_verdict(self):
        # review-lane reads the LAST line of stdout+stderr as the verdict, so a warning on stderr hides GATED.
        self.warm_cache(used=90)
        pol = self.t / "pol.sh"
        pol.write_text("#!/bin/bash\necho not-a-number\n")
        env = {k: v for k, v in self.env.items() if k != "CODEX_GATE_PCT"}
        env["POL_SH"] = str(pol)
        env["CODEX_GATE_MAX_AGE_S"] = "999999"
        r = subprocess.run([sys.executable, str(BIN / "codex-usage-gate.py")], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertTrue(r.stdout.strip().splitlines()[-1].startswith("GATED"), r.stdout)
        self.assertIn("policy threshold unreadable", r.stdout)

    def test_an_rpc_error_is_reported_as_the_server_said_it(self):
        r = self.gate("--fresh", extra_env={"STUB_APP": "rpcerror"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("rpc error", r.stdout)
        self.assertIn("not signed in", r.stdout)
        self.assertNotIn("NameError", r.stdout)

    def test_a_zero_threshold_is_a_value_not_unset(self):
        self.warm_cache(used=10)
        r = self.gate(extra_env={"CODEX_GATE_PCT": "0", "CODEX_GATE_MAX_AGE_S": "999999"})
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("GATED"))


class SetupMap(unittest.TestCase):
    """`codex-setup-map.py` follows the same skills folder the installer was told to use."""

    def test_the_skills_folder_override_is_the_folder_inspected(self):
        adapter = REAL_CLAUDE / "adapters/codex"
        with tempfile.TemporaryDirectory() as td:
            home, skills = Path(td) / "home", Path(td) / "elsewhere"
            home.mkdir()
            skills.mkdir()
            (home / ".claude").symlink_to(REAL_CLAUDE)
            names = [l.strip() for l in (adapter / "skills.list").read_text().splitlines() if l.strip() and not l.startswith("#")]
            for name in names + ["core-dump"]:
                mine = adapter / "skills" / name
                target = mine if (mine / "SKILL.md").is_file() else REAL_CLAUDE / "skills" / name
                if target.is_dir():
                    (skills / name).symlink_to(target)

            def skill_checks(*extra):
                r = subprocess.run([sys.executable, str(BIN / "codex-setup-map.py"), "--home", str(home), "--json", *extra],
                                   capture_output=True, text=True, timeout=60)
                self.assertTrue(r.stdout, r.stderr)
                return {c["name"]: c["ok"] for c in json.loads(r.stdout)["checks"] if c["name"].startswith("gcc_skill:") or c["name"] == "codex_skill:core-dump"}

            self.assertFalse(any(skill_checks().values()))
            found = skill_checks("--agents-skills", str(skills))
            self.assertTrue(found["codex_skill:core-dump"])
            self.assertTrue(all(found.values()), found)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""The gcc-topic note shows once when a topic's checks were skipped, and never when one ran.

Run: python3 ~/.claude/scripts/hooks/gcc-topic-stop.test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("GCC_TOPIC_HOOK", os.path.join(HERE, "gcc-topic-stop.py"))
ENGINE = os.path.join(HERE, "..", "gcc-topic", "topics.py")
SMOKE = "bash ~/.claude/scripts/tui/smoke.sh --keys \"j j\" -- mytool"
EDIT = ("Edit", {"file_path": "/repo/mytool"})


def bash(command):
    return ("Bash", {"command": command})


class Note(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = dict(os.environ, HOOK_TEST="1", GCC_TOPIC_STATE=os.path.join(self.tmp.name, "state"),
                        GCC_TOPIC_LOG=os.path.join(self.tmp.name, "log.jsonl"), WARN_LOG_STORE=os.path.join(self.tmp.name, "warn.jsonl"))
        self.rows = []
        self.ask("gcc cli best practices")

    def ask(self, prompt):
        subprocess.run([sys.executable, ENGINE, "match"], input=prompt, text=True, capture_output=True, env=dict(self.env, CLAUDE_HINT_SID="s1"))

    def did(self, *calls, at="2099-01-01T00:00:00.000Z"):
        self.rows += [{"type": "assistant", "timestamp": at, "message": {"content": [{"type": "tool_use", "name": n, "input": a}]}} for n, a in calls]

    def stop(self, session="s1", **more):
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(transcript, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in self.rows) + "not json \"tool_use\"\n")
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(dict({"session_id": session, "transcript_path": transcript}, **more)),
                           capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertNotIn("decision", r.stdout)   # a note, never a block
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else ""

    def ledger(self):
        with open(self.env["GCC_TOPIC_LOG"]) as f:
            return [json.loads(line)["event"] for line in f]

    def test_a_skipped_check_is_named_once(self):
        self.did(EDIT)
        self.assertIn("smoke.sh", self.stop())
        self.assertEqual(self.stop(stop_hook_active=True), "")
        self.did(EDIT)
        self.assertEqual(self.stop(), "")
        self.assertEqual(self.ledger(), ["hint", "note", "skipped"])

    def test_a_check_that_ran_keeps_it_quiet(self):
        for command in (SMOKE, "python3 /Users/x/.claude/scripts/tui/lint.py mytool", "bash ~/.claude/scripts/tui/smoke.sh --keys '|' -- mytool"):
            with self.subTest(command):
                self.setUp()
                self.did(EDIT, bash(command))
                self.assertEqual(self.stop(), "")
                self.assertEqual(self.ledger(), ["hint", "ran"])

    def test_a_check_run_because_of_the_note_is_recorded(self):
        self.did(EDIT)
        self.stop()
        self.did(bash(SMOKE))
        self.assertEqual(self.stop(stop_hook_active=True), "")
        self.assertEqual(self.ledger(), ["hint", "note", "ran"])
        with open(self.env["WARN_LOG_STORE"]) as f:
            self.assertEqual([json.loads(line).get("heeded") for line in f][-1], "true")

    def test_reading_a_check_is_not_running_it(self):
        self.did(EDIT, bash("rg -n def ~/.claude/scripts/tui/lint.py"), ("Read", {"file_path": "/x/tui/smoke.sh"}))
        self.assertIn("lint.py", self.stop())

    def test_a_shell_write_counts_as_a_change(self):
        for command in ("sed -i '' s/a/b/ /repo/tool.py", "cat > /repo/tool.py <<'E'\nx\nE", "cp /tmp/new.sh /repo/new.sh"):
            with self.subTest(command):
                self.setUp()
                self.did(bash(command))
                self.assertIn("gcc::cli", self.stop())

    def test_nothing_worth_checking_stays_quiet(self):
        self.did(EDIT, at="2000-01-01T00:00:00.000Z")   # before the owner named the topic
        self.did(("Write", {"file_path": "/repo/notes.md"}), ("Write", {"file_path": "/private/tmp/x/try.py"}),
                 bash("ls -la 2>/dev/null"), bash("note.sh 'old -> /repo/tool.py, x > y'"), bash("cat <<'E'\ncp a /repo/b.py\nE"))
        self.assertEqual(self.stop(), "")
        self.did(EDIT)
        self.assertEqual(self.stop(session="other"), "")
        self.assertIn("gcc::cli", self.stop(background_tasks=[{"status": "running", "command": "gcc-gh watch 12"}]))   # a watch can run all day

    def test_a_check_from_before_the_change_does_not_count(self):
        self.did(bash(SMOKE), EDIT)
        self.assertIn("smoke.sh", self.stop())

    def test_naming_a_check_is_not_running_it(self):
        lint = "python3 ~/.claude/scripts/tui/lint.py mytool"
        self.did(EDIT, ("TaskCreate", {"subject": lint}), ("Agent", {"prompt": SMOKE}), bash("echo " + lint), bash("git commit -m 'ran %s'" % lint))
        self.assertIn("lint.py", self.stop())

    def test_a_topic_named_after_the_change_is_not_owed_a_check(self):
        self.did(EDIT, at="2000-01-01T00:00:00.000Z")
        self.ask("gcc html guidelines")
        self.did(bash(SMOKE))
        self.assertEqual(self.stop(), "")

    def test_a_picture_read_after_the_change_checks_a_screen(self):
        self.ask("gcc ui guidelines")
        self.did(("Edit", {"file_path": "/repo/a.css"}), ("mcp__claude-in-chrome__computer", {"action": "screenshot"}))
        self.assertEqual(self.stop(), "")

    def test_the_sessions_own_notes_are_not_writing(self):
        self.ask("gcc writing rules")
        self.did(("Write", {"file_path": "/repo/_x.claude.md"}), ("Edit", {"file_path": "/r/skills/runtime-notes.md"}))
        self.assertEqual(self.stop(), "")
        self.did(("Write", {"file_path": "/repo/README.md"}))
        self.assertIn("gcc::writing", self.stop())

    def test_only_topics_with_a_check_it_can_see(self):
        self.ask("gcc guidance on planning")
        self.did(EDIT)
        self.assertNotIn("gcc::plan", self.stop())

    def test_a_missing_or_empty_payload_is_silent(self):
        for text in ("", "[]", "{}", '{"session_id": "s1"}'):
            r = subprocess.run([sys.executable, HOOK], input=text, capture_output=True, text=True, env=self.env)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()

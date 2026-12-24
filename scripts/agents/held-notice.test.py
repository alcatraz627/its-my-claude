#!/usr/bin/env python3
"""A held permission question reaches the phone, an answered one does not. Run: python3 held-notice.test.py"""
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HOOK = pathlib.Path(__file__).resolve().parent.parent / "permission-notify.sh"
ASK = {"command": "adb install app.apk"}


class HeldNotice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.got = got = []

        class Phone(http.server.BaseHTTPRequestHandler):
            def do_GET(self):   # and Frontdesk's health
                self.send_response(200)
                self.end_headers()

            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        self.phone = http.server.HTTPServer(("127.0.0.1", 0), Phone)
        threading.Thread(target=self.phone.serve_forever, daemon=True).start()
        self.addCleanup(self.phone.server_close)
        self.addCleanup(self.phone.shutdown)
        subs = self.dir / "sid/subagents"
        subs.mkdir(parents=True)
        self.transcript = subs / "agent-a1.jsonl"
        (subs / "agent-a1.meta.json").write_text('{"name": "page-builder"}')
        self.says("assistant", {"type": "tool_use", "id": "t1", "name": "Bash", "input": ASK})

    def says(self, who, block, ago=0):
        at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - ago))
        with open(self.transcript, "a") as f:
            f.write(json.dumps({"type": who, "timestamp": at, "message": {"role": who, "content": [block]}}) + "\n")

    def ask(self, here, tool="Bash", stands=1.0, agent="a1", desk=None):
        s4s = self.dir / "s4s"
        s4s.write_text("#!/bin/bash\necho '%s'\n" % json.dumps({"watching": True, "owner": {"here": here}}))
        s4s.chmod(0o755)
        (self.dir / "afplay").write_text("#!/bin/bash\n")
        (self.dir / "afplay").chmod(0o755)
        req = {"permission_mode": "default", "tool_name": tool, "tool_input": ASK, "cwd": "/x/csync", "session_id": "sid",
               "transcript_path": str(self.dir / "sid.jsonl"), "agent_id": agent}
        env = dict(os.environ, PATH="%s:%s" % (self.dir, os.environ["PATH"]), TTY_PATH=str(self.dir / "tty"), HELD_NOTICE_S4S=str(s4s),
                   HELD_NOTICE_URL="http://127.0.0.1:%d/notify" % self.phone.server_port, HELD_NOTICE_EVERY="0.1",
                   HELD_NOTICE_ASKS=str(self.dir / "asks"), HELD_NOTICE_DESK=desk or "http://127.0.0.1:%d/health" % self.phone.server_port, HELD_NOTICE_FOR=str(stands))
        subprocess.run(["bash", str(HOOK)], input=json.dumps(req), text=True, env=env, timeout=30)
        return self.got

    def test_a_sub_agents_question_reaches_the_phone_at_once_when_the_owner_is_away(self):
        got = self.ask(here=False, stands=60)
        self.assertEqual(got, [{"app": "gcc", "title": "page-builder waits for approval", "text": "csync\nBash: adb install app.apk"}])
        self.assertIn("Permission Required: Bash: adb install", (self.dir / "tty").read_text(), "the Mac says it too")

    def test_an_answer_while_the_owner_is_here_sends_nothing(self):
        threading.Timer(0.5, self.says, ("user", {"type": "tool_result", "tool_use_id": "t1"})).start()
        self.assertEqual(self.ask(here=True, stands=20), [])

    def test_a_question_that_stands_is_sent_even_with_the_owner_here(self):
        self.says("user", {"type": "tool_result", "tool_use_id": "another call"})
        self.says("user", {"type": "tool_result", "tool_use_id": "t1"}, ago=60)   # the same command, run and done before
        self.assertEqual(len(self.ask(here=True)), 1)

    def test_a_question_frontdesk_shows_is_left_to_it_and_only_while_it_runs(self):
        (self.dir / "asks").mkdir()
        (self.dir / "asks/sid--0a0a0a0a.json").write_text(json.dumps({"tool": "Bash", "agent": "another"}))
        self.assertEqual(len(self.ask(here=False)), 1, "another agent's question is not this one")
        (self.dir / "asks/sid--0b0b0b0b.json").write_text(json.dumps({"tool": "Bash", "agent": "a1"}))
        self.assertEqual(len(self.ask(here=False)), 1)
        self.assertEqual(len(self.ask(here=False, desk="http://127.0.0.1:9/health")), 2, "Frontdesk is down")

    def test_a_question_with_its_own_road_is_left_out(self):
        self.assertEqual(self.ask(here=False, tool="AskUserQuestion", agent=""), [])


if __name__ == "__main__":
    unittest.main()

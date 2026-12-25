#!/usr/bin/python3
"""Checks the shared progress line and the five-minute last result, from Python and from a shell tool.

Run: python3 ~/.claude/scripts/tui/scan.test.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scan  # noqa: E402


class Last(unittest.TestCase):
    def setUp(self):
        scan.STORE = Path(tempfile.mkdtemp())
        self.kept = scan.LastScan("tool", "/a", 50)

    def tearDown(self):
        shutil.rmtree(scan.STORE, ignore_errors=True)

    def test_kept_per_question_until_five_minutes_pass(self):
        self.assertIsNone(self.kept.load())
        self.kept.save("rows", time.time())
        self.assertEqual(self.kept.load()[0], "rows")
        self.assertIsNone(scan.LastScan("tool", "/b", 50).load())
        os.utime(self.kept.path, (time.time() - 301,) * 2)
        self.assertIsNone(self.kept.load())

    def test_a_date_in_the_future_or_a_broken_file_is_no_result(self):
        self.kept.save("rows", time.time())
        os.utime(self.kept.path, (time.time() + 99,) * 2)
        self.assertIsNone(self.kept.load())
        for broken in (b"\xff\xfe\x00", b"", b"half a row"):
            self.kept.path.write_bytes(broken)
            self.assertIsNone(self.kept.load())

    def test_dropped_after_a_delete_with_any_scan_begun_before_it(self):
        began = time.time()
        self.kept.save("rows", began)
        self.kept.drop()
        self.assertIsNone(self.kept.load())
        self.kept.save("rows from before", began)
        self.assertIsNone(self.kept.load())
        time.sleep(0.01)    # the same second as the delete, and still after it
        since = subprocess.run(["bash", "-c", f'. "{HERE}/scan.sh"; tui_scan_now'], capture_output=True, text=True).stdout
        self.kept.save("rows from after", float(since))
        self.assertEqual(self.kept.load()[0], "rows from after")

    def test_changes_name_only_what_differs(self):
        self.assertEqual(scan.changes("a\nb\nc", "a\nc\nd"), ["- b", "+ d"])
        self.assertEqual(scan.changes("a", "a"), [])


@unittest.skipUnless(shutil.which("tmux"), "needs tmux")
class OnScreen(unittest.TestCase):
    def smoke(self, body, *options):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        tool = folder / "tool.sh"
        tool.write_text(f'. "{HERE}/colors.sh"; tui_colors_init; . "{HERE}/scan.sh"\n' + body)
        got = subprocess.run(["bash", str(HERE / "smoke.sh"), "--by-path", "--may-exit", "--alive", *options, "--", "bash", str(tool)],
                             capture_output=True, text=True)
        return got.returncode, got.stdout

    def test_a_shell_tool_with_the_line_is_alive_and_leaves_only_its_summary(self):
        code, out = self.smoke('echo a tool that takes its time and shows it\ntui_progress "measuring"\n'
                               'for i in 1 2 3; do tui_progress_at $i 3 "folder $i"; sleep 1; done\n'
                               'tui_progress_end "measured 3 folders"\n')
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"✓ measured 3 folders  \ds")
        self.assertNotIn("measuring", out)

    def test_silence_at_the_start_or_in_the_middle_fails(self):
        code, out = self.smoke("sleep 1.6; echo a first word that comes far too late for anyone\n")
        self.assertEqual(code, 1, out)
        self.assertIn("nothing on the screen for the first", out)
        code, out = self.smoke("echo a first word that comes in good time; sleep 3; echo and the rest\n")
        self.assertEqual(code, 1, out)
        self.assertIn("stood still for", out)

    @unittest.skipUnless(shutil.which("fzf"), "needs fzf")
    def test_a_picker_on_an_old_result_reads_again_behind_it_and_keeps_the_marks(self):
        again = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, again, True)
        body = (f"""printf 'an old row to mark\\ta\\nan old row that goes\\tb\\n' | fzf --multi --id-nth 2 --delimiter '\\t' """
                f"""--with-nth 1 --prompt 'scanned 2 min ago > ' --bind "$(tui_scan_behind '{again}' 'ready > ' """
                f""""sleep 2; printf 'a new row on top, found by the second scan\\tc\\nan old row to mark\\ta\\n'")"\n""")
        code, out = self.smoke(body, "--until", "scanned 2 min ago", "--wait", "0.3", "--keys", "Tab", "--expect", "scanned 2 min ago", "--expect", "(1)")
        self.assertEqual(code, 0, out)
        (again / "again").unlink()
        code, out = self.smoke(body, "--until", "scanned 2 min ago", "--wait", "1.6", "--keys", "Tab",
                               "--expect", "ready >", "--expect", "(1)", "--expect", "a new row on top, found by the second scan")
        self.assertEqual(code, 0, out)
        self.assertNotIn("an old row that goes", out)

    def test_away_from_a_terminal_each_phase_is_one_plain_line(self):
        got = subprocess.run(["bash", "-c", f'. "{HERE}/scan.sh"; tui_progress "measuring"; tui_progress_at 1 2; tui_progress_end "measured"; echo data'],
                             capture_output=True, text=True)
        self.assertEqual((got.stdout, got.stderr), ("data\n", "▸ measuring\n✓ measured\n"))


if __name__ == "__main__":
    unittest.main()

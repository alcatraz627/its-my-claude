#!/usr/bin/python3
"""Checks that lint.py flags a real fzf screen and leaves a usage comment or a sourced library alone.

Run: python3 ~/.claude/scripts/tui/lint.test.py
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lint  # noqa: E402

SCREEN = '#!/usr/bin/env bash\nset -u\nmain() { fzf --preview "echo {}" < /dev/null; }\nmain\n'
USAGE_ONLY = "#!/usr/bin/env bash\n# usage: fzf --preview 'tool {}' is how a caller runs it\necho hi\n"


def written(text, executable):
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "tool.sh")
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755 if executable else 0o644)
    return path


def codes(path):
    return [code for _, code, _ in lint.findings(path)]


class Screens(unittest.TestCase):
    def test_a_real_screen_without_pipefail_is_flagged(self):
        self.assertIn("A11", codes(written(SCREEN, executable=True)))

    def test_a_usage_comment_naming_fzf_is_not_a_screen(self):
        self.assertEqual(codes(written(USAGE_ONLY, executable=True)), [])
        self.assertEqual(lint.screens([os.path.dirname(written(USAGE_ONLY, executable=True))]), [])

    def test_a_sourced_library_is_not_asked_for_pipefail(self):
        self.assertEqual(codes(written(SCREEN, executable=False)), [])

    def test_a_non_executable_screen_with_callbacks_is_still_checked(self):
        callback = "--_" + "_feed"  # kept apart so a scan of this test file does not report the sample
        with_callbacks = SCREEN + 'case "${1:-}" in %s) echo a ;; esac\n' % callback
        self.assertIn("A11", codes(written(with_callbacks, executable=False)))
        self.assertIn("A22", codes(written(with_callbacks, executable=False)))
        self.assertNotIn("A22", codes(written(with_callbacks, executable=True)))

    def test_a_message_painted_over_by_the_next_screen(self):
        lost = SCREEN + 'printf "saved"\nexec "$SELF" --at 1\n'
        waits = SCREEN + 'printf "saved"\nread -r _ </dev/tty\nexec "$SELF" --at 1\n'
        self.assertIn("A17", codes(written(lost, executable=True)))
        self.assertNotIn("A17", codes(written(waits, executable=True)))

    def test_a_tracked_list_reloads_last(self):
        tracked = SCREEN + "fzf --track --id-nth 1 --bind '%s'\n"
        self.assertIn("A29", codes(written(tracked % "x:reload(a b)+change-header(done)", executable=True)))
        self.assertNotIn("A29", codes(written(tracked % "x:change-header(done)+reload(a b)", executable=True)))

    def test_one_key_read_inside_an_fzf_action(self):
        inside = SCREEN + "fzf --bind 'x:transform(ask)'\nask() { read -rsn1 key; }\n"
        self.assertIn("A13", codes(written(inside, executable=True)))
        self.assertNotIn("A13", codes(written(SCREEN + "read -rsn1 key\n", executable=True)))

    def test_a_colour_that_vanishes_on_a_light_terminal(self):
        self.assertIn("A24", codes(written(SCREEN + 'printf "\\033[38;5;252mhi"\n', executable=True)))
        self.assertNotIn("A24", codes(written(SCREEN + 'printf "\\033[36mhi"\n', executable=True)))


if __name__ == "__main__":
    unittest.main()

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


if __name__ == "__main__":
    unittest.main()

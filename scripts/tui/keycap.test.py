#!/usr/bin/python3
"""Checks the shortcut names and the key window's rules, without opening the window.

Run: python3 ~/.claude/scripts/tui/keycap.test.py
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keycap  # noqa: E402


def pressed(events):
    out = subprocess.run([keycap.helper(), "--replay", events], capture_output=True, text=True).stdout
    got = json.loads(out)
    return keycap.name_of(got) if "code" in got else next(iter(got))


class Names(unittest.TestCase):
    def test_one_spelling(self):
        self.assertEqual(keycap.parse("Cmd+Alt+Control+Space")["name"], "ctrl+option+cmd+space")
        self.assertEqual(keycap.show("option+ctrl+space"), "⌃⌥Space")
        self.assertEqual(keycap.show("right-option"), "right ⌥")

    def test_what_is_refused(self):
        for bad in ("", "d", "shift+d", "space", "cmd+c", "option", "ctrl+option", "hyper+d", "ctrl+nosuch"):
            self.assertTrue(keycap.problem(bad), bad)
        for good in ("f6", "right-option", "fn", "ctrl+option+space", "cmd+shift+d"):
            self.assertEqual(keycap.problem(good), "", good)


class Window(unittest.TestCase):
    def test_combination_completes_on_the_key(self):
        self.assertEqual(pressed("m59 m58 k49:ctrl+option"), "ctrl+option+space")

    def test_one_modifier_completes_when_let_go(self):
        self.assertEqual(pressed("m61"), "waiting")
        self.assertEqual(pressed("m61 m61"), "right-option")

    def test_two_modifiers_let_go_are_not_one(self):
        self.assertEqual(pressed("m59 m61 m61 m59"), "waiting")

    def test_escape_cancels_only_alone(self):
        self.assertEqual(pressed("k53"), "cancelled")
        self.assertEqual(pressed("m59 k53:ctrl"), "ctrl+escape")


if __name__ == "__main__":
    unittest.main()

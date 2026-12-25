#!/usr/bin/env python3
"""Reading a transcript from its end gives the same lines as reading all of it, for a fraction of the memory.

Run: python3 ~/.claude/scripts/hooks/transcript_tail.test.py
"""
import os
import sys
import tempfile
import tracemalloc
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transcript_tail import last_lines, newest_first  # noqa: E402


class Tail(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp()
        os.close(fd)
        self.addCleanup(os.remove, self.path)

    def write(self, data):
        with open(self.path, "wb") as f:
            f.write(data)

    def test_same_lines_wherever_a_block_cuts(self):
        for data in (b"", b"\n", b"a", b"a\n", b"a\nb", b"\n\n", b"a\n\nb\n", "\u00e9x\n\U0001F600y\n".encode() * 9, b"\xff\nok\n"):
            self.write(data)
            with open(self.path, errors="replace") as f:
                want = [line.rstrip("\n") for line in f]
            for block in (1, 2, 3, 7, 1 << 20):
                self.assertEqual(list(newest_first(self.path, block))[::-1], want, (data[:12], block))
            self.assertEqual(last_lines(self.path, 2), want[-2:])

    def test_a_long_file_costs_only_its_end(self):
        self.write((b"x" * 999 + b"\n") * 40_000)
        tracemalloc.start()
        self.assertEqual(len(last_lines(self.path, 10)), 10)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertLess(peak, 5_000_000)


if __name__ == "__main__":
    unittest.main()

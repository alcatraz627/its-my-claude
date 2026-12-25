"""Reads a session transcript from its end, so a hook pays for the turn it looks at and not for the whole file.

A long session's transcript passes 2 GB. Four end-of-reply hooks each loaded all of it to see the last
few lines, and took 8 to 16 GB of memory apiece until the safeguard stopped them.
"""
from itertools import islice


def newest_first(path, block=1 << 20):
    """Each line of the file, the last one first, without its line ending. Raises OSError as open() does."""
    with open(path, "rb") as f:
        at = f.seek(0, 2)
        parts, first = [], True   # the pieces of a line whose start is still to be read, last piece first
        while at > 0:
            size = min(block, at)
            at -= size
            f.seek(at)
            rows = f.read(size).split(b"\n")
            if first and rows[-1] == b"":
                rows.pop()   # the file's own last newline ends a line; it does not start one
            first = False
            if not rows:
                continue
            parts.append(rows.pop())
            while rows:
                yield b"".join(reversed(parts)).decode("utf-8", "replace")
                parts = [rows.pop()]
        if parts:
            yield b"".join(reversed(parts)).decode("utf-8", "replace")


def last_lines(path, count):
    """The last `count` lines, oldest first."""
    return list(islice(newest_first(path), count))[::-1]

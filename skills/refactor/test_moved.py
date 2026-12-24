#!/usr/bin/env python3
"""moved.py has to notice a lost line, an added one and a swapped one, and stay quiet on a clean move. python3 test_moved.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parent / "moved.py"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}
KEEP = "function keep() {\n  first();\n  second();\n}\n"
SEND = "function send() {\n  open();\n  write();\n  this.app.say();\n}\n"

with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp)
    git = lambda *a: subprocess.run(["git", "-C", tmp, *a], check=True, capture_output=True, env=ENV)

    def moved(*args):
        done = subprocess.run([sys.executable, str(TOOL), "--from", "HEAD", *args], cwd=tmp, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    git("init", "-qb", "main")
    (repo / "all.js").write_text(KEEP + "\n" + SEND)
    git("add", "-A")
    git("commit", "-qm", "start")
    to = ("all.js", "--to", "all.js", "send.js")

    (repo / "all.js").write_text(KEEP)
    (repo / "send.js").write_text(SEND.replace("  ", "    "))
    code, said = moved(*to)
    assert code == 0 and "Only before: 0" in said and "Only now: 0" in said and "Seams: 0" in said, said

    (repo / "send.js").write_text(SEND.replace("  write();\n", ""))
    code, said = moved(*to)
    assert code == 1 and "Only before: 1\n  write();" in said and "Only now: 0" in said, said

    (repo / "send.js").write_text(SEND.replace("  open();\n  write();\n", "  write();\n  open();\n"))
    code, said = moved(*to)
    assert code == 0 and "Seams: 3" in said and "send.js:2  write();" in said, said

    (repo / "send.js").write_text(SEND.replace("this.app.say", "app.say"))
    assert moved(*to)[0] == 1
    assert moved(*to, "--swap", r"this\.app\.=>app.")[0] == 0

    assert moved("none.js")[0] == 2 and moved(*to, "--swap", "nothing")[0] == 2
print("moved: all checks passed")

#!/usr/bin/env python3
"""The three lines that pick a dumped session back up, and the places they are shown.

After a /core-dump the owner has three ways on: /catchup after a /clear in the
same terminal, a fresh session in a new one, or bfb's Resumes note for later.
finalize.py files the checkpoint in that note by itself; this also prints the
lines in gray once Claude Code has closed, when the session left a dump.

Usage: resume_lines.py show NAME PATH     the three lines, plain
       resume_lines.py exit               as a SessionEnd hook, payload on stdin
`exit` always returns 0 and prints nothing when there is no dump to resume.
Mute it with: touch ~/.claude/.no-exit-resume-lines
Test seams: CK_ZBFB is the zbfb to run; CK_TTY is written to instead of the terminal.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ckutil as ck  # noqa: E402


def lines(name, path):
    catchup = "/catchup at " + path
    clo = 'clo -n %s "%s"' % (shlex.quote(name), catchup)
    return [catchup, clo, "zbfb session " + shlex.quote(clo)]


def file_in_bfb(name, path):
    """Add the checkpoint to bfb's Resumes note. Returns one report line for finalize."""
    by_hand = lines(name, path)[2]
    exe = os.environ.get("CK_ZBFB") or shutil.which("zbfb")
    if not exe:
        return "WARN: zbfb is not installed, so the checkpoint is not in bfb's Resumes"
    try:
        p = subprocess.run([exe, "session", "add", lines(name, path)[1]], capture_output=True, text=True, timeout=20)
        said = re.sub(r"\s+", " ", (p.stdout or p.stderr or "").strip())
        ok = p.returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        said, ok = str(e), False
    if ok:
        return "OK: in bfb's Resumes (%s)" % (said[:120] or name)
    return "WARN: not added to bfb's Resumes (%s); by hand: %s" % (said[:160] or "no reason given", by_hand)


def dump_of(sid):
    """The last real dump a session wrote, as (name, path), if its file is still there."""
    found = None
    try:
        rows = ck.read_text(os.path.join(ck.claude_home(), "checkpoints", "index.jsonl")).splitlines()
    except OSError:
        return None
    for row in rows:
        if sid not in row:
            continue
        try:
            r = json.loads(row)
        except ValueError:
            continue
        if r.get("kind") == "core-dump" and sid in (r.get("session_uuid"), r.get("session_id")):
            found = r
    if not found or not os.path.isfile(found.get("checkpoint_path") or ""):
        return None
    return found.get("name") or found.get("session_id") or "", found["checkpoint_path"]


def terminal():
    """The terminal Claude Code runs in. A hook has none of its own, so climb to the first parent that does."""
    if os.environ.get("CK_TTY"):
        return os.environ["CK_TTY"]
    pid = os.getppid()
    for _ in range(8):
        try:
            out = subprocess.run(["ps", "-o", "tty=,ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.split()
        except (OSError, subprocess.TimeoutExpired):
            return None
        if len(out) < 2:
            return None
        if out[0].startswith("tty"):
            return "/dev/" + out[0]
        pid = out[1]
        if pid in ("0", "1"):
            return None
    return None


def on_exit():
    if os.path.exists(os.path.join(ck.claude_home(), ".no-exit-resume-lines")):
        return
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    sid = d.get("session_id") or ""
    # After /clear or a switch to another session the program is still on screen.
    if not sid or d.get("reason") in ("clear", "resume") or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        return
    got = dump_of(sid)
    tty = terminal() if got else None
    if not tty:
        return
    plain = os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb"
    with open(tty, "a", encoding="utf-8") as fh:
        for ln in lines(*got):
            fh.write(ln + "\n" if plain else "\033[2m%s\033[0m\n" % ln)


def main(argv):
    if argv[:1] == ["exit"]:
        try:
            on_exit()
        except Exception:  # a hook never gets in the way of closing
            pass
        return 0
    if argv[:1] == ["show"] and len(argv) == 3:
        print("\n".join(lines(argv[1], argv[2])))
        return 0
    print(__doc__.strip(), file=sys.stderr)
    return 0 if argv[:1] in (["-h"], ["--help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

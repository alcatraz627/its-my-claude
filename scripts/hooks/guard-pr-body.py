#!/usr/bin/env python3
"""Holds a pull request body that is not in the shape the owner accepts.

Before `gh pr create` or `gh pr edit` sends a body, this names the lines a
reviewer would bounce off: a Verdict line, "verification boundary", "not verified
by hand", a heading that counts sentences, a hard-wrapped paragraph. The shape is
the contract in skills/pr-description/SKILL.md; screenshots belong to the gcc-gh
check pr.screenshots.

A body is refused once, with the offending lines; the same body sent again goes
through with a note (additionalContext, the channel gcc-gh passes on).
Mute: GUARD_PR_BODY_OFF=1, or touch ~/.claude/.no-pr-body-gate.
Test: python3 guard-pr-body.test.py
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK_ID = "guard-pr-body"
MUTE = os.path.expanduser("~/.claude/.no-pr-body-gate")
STATE_DIR = os.environ.get("GUARD_PR_BODY_STATE", os.path.expanduser("~/.claude/state/pr-body-guard"))
MAX_BLOCKS = 1
MAX_SHOWN = 3   # offending lines printed per rule

# The sibling guard already knows how to pull a body out of a gh command line
# (flags, files, $(cat <<EOF) heredocs), so its readers are reused, not copied.
_spec = importlib.util.spec_from_file_location("guard_gh_prose", os.path.join(HERE, "guard-gh-prose.py"))
ghp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ghp)
shellparse = ghp.shellparse


# The five prose rules. Each takes the body's lines and returns [(line number, text)].

VERDICT = re.compile(r"^\s*(#{1,6}\s*|[-*]\s+)?(\*\*|__)?verdict(\*\*|__)?\s*([:\-]|$)", re.I)
BOUNDARY = re.compile(r"verification\s+boundary", re.I)
BY_HAND = re.compile(r"not\s+verified\s+by\s+hand", re.I)
COUNT_WORDS = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|several)"
COUNTED_HEADING = re.compile(r"^\s*#{1,6}\s.*\b" + COUNT_WORDS + r"[\s-]+(sentences?|lines?|paragraphs?|bullets?|words?)\b", re.I)
FENCE = re.compile(r"^\s*(```|~~~)")
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s")
WRAP_MARGINS = (72, 80)   # git's commit margin and the usual editor margin
WRAP_SLACK = 12           # a filled line sits within this many columns of the margin


def check_verdict(lines):
    return [(n, t) for n, t in enumerate(lines, 1) if VERDICT.search(t)]


def check_boundary(lines):
    return [(n, t) for n, t in enumerate(lines, 1) if BOUNDARY.search(t)]


def check_by_hand(lines):
    return [(n, t) for n, t in enumerate(lines, 1) if BY_HAND.search(t)]


def check_counted_heading(lines):
    return [(n, t) for n, t in enumerate(lines, 1) if COUNTED_HEADING.search(t)]


def prose_blocks(lines):
    """Runs of consecutive prose lines as [(line number, text)]: a blank line, a
    heading, a table row, html, a quote, a fence or a new list item ends a run."""
    blocks, cur, in_fence = [], [], False
    for n, t in enumerate(lines, 1):
        if FENCE.match(t):
            in_fence = not in_fence
            blocks.append(cur)
            cur = []
            continue
        s = t.strip()
        if in_fence or not s or s[0] in "|<>#" or s == "---":
            blocks.append(cur)
            cur = []
            continue
        if LIST_ITEM.match(t):
            blocks.append(cur)
            cur = []
        cur.append((n, t.rstrip()))
    blocks.append(cur)
    return [b for b in blocks if b]


def check_wrapped(lines):
    """Lines of a paragraph or list item that were broken at a fixed margin: two
    or more lines each filled to the margin, where the next line's first word
    would not have fit."""
    hits = []
    for block in prose_blocks(lines):
        for margin in WRAP_MARGINS:
            filled = []
            for (n, t), (_n2, nxt) in zip(block, block[1:]):
                words = nxt.split()
                if words and margin - WRAP_SLACK <= len(t) <= margin and len(t) + 1 + len(words[0]) > margin:
                    filled.append((n, t))
            if len(filled) >= 2:
                hits += filled
                break
    return hits


RULES = [
    ("verdict", "a Verdict line: say what changed and what was checked, and leave the ruling to the reviewer", check_verdict),
    ("boundary", "the phrase \"verification boundary\": list what the scripts cover and what only a hand pass covered", check_boundary),
    ("by-hand", "\"not verified by hand\": name the gap under \"Covered by the scripts only\"", check_by_hand),
    ("counted-heading", "a heading that counts sentences: a heading names the topic", check_counted_heading),
    ("wrapped", "a paragraph hard-wrapped at the editor margin: write each paragraph or bullet on one line", check_wrapped),
]


# Reading the command

def cd_target(c, here):
    """The directory a `cd` command moves to, or `here` when it cannot be told
    (a variable, `cd -`, no argument)."""
    args = [w for w in c.words()[1:] if not w.startswith("-") or w == "-"]
    if not args or args[0] == "-" or "$" in args[0]:
        return here
    target = os.path.expanduser(args[0])
    return os.path.normpath(target if os.path.isabs(target) else os.path.join(here or ".", target))


def pr_posts(cmd, cwd):
    """[(verb, body)] for each `gh pr create` or `gh pr edit` that carries a body.
    A relative body file is read from the directory the command's own `cd`s led
    to, and a `-F -` body is only a heredoc fed to that gh command."""
    parse = shellparse.parse(cmd)
    here = cwd
    out = []
    for c in parse.commands:
        if c.name == "cd":
            here = cd_target(c, here)
            continue
        if c.name != "gh":
            continue
        sub = shellparse.subcommand_words(c)
        if sub[:2] not in (["pr", "create"], ["pr", "edit"]):
            continue
        words = c.words()[1:]
        bodies = [ghp.resolve(v, here) for _f, v in ghp.flag_values(words, ghp.BODY_FLAGS)]
        for _f, v in ghp.flag_values(words, ghp.FILE_FLAGS):
            if v == "-":
                bodies += [h.body for h in parse.heredocs if h.owner is not None and parse.commands[h.owner] is c]
            else:
                got = ghp.read_file(v, here)
                if got is not None:
                    bodies.append(got)
        out += [(sub[1], b) for b in bodies if b and b.strip()]
    return out


def findings(body):
    """[(rule name, why, [(line, text)])] for every rule the body trips."""
    lines = body.splitlines()
    found = []
    for name, why, check in RULES:
        hits = check(lines)
        if hits:
            found.append((name, why, hits))
    return found


def render(verb, found):
    out = ["PR BODY SHAPE: this body for `gh pr %s` has %d thing%s to fix before it goes up." % (verb, len(found), "" if len(found) == 1 else "s")]
    for name, why, hits in found:
        out.append("- %s: %s" % (name, why))
        for n, t in hits[:MAX_SHOWN]:
            out.append("    line %d: %s" % (n, t.strip()[:100]))
        if len(hits) > MAX_SHOWN:
            out.append("    (%d more)" % (len(hits) - MAX_SHOWN))
    out.append("The shape is in ~/.claude/skills/pr-description/SKILL.md. Fix these, then run the same command again; "
               "the same body is let through the second time.")
    return "\n".join(out)


# Once-per-body state, one small file per session. The file name carries the whole
# session id (hashed), and every open refuses to follow a symbolic link, so a link
# planted at that name cannot make this hook overwrite another file.

def state_path(sid):
    return os.path.join(STATE_DIR, "prbody-%s.json" % hashlib.sha1((sid or "unknown").encode("utf-8", "replace")).hexdigest())


def load(sid):
    try:
        with os.fdopen(os.open(state_path(sid), os.O_RDONLY | os.O_NOFOLLOW)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"seen": {}}


def save(sid, st):
    """True when the state was kept. A body can only be held once if this holds."""
    try:
        os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
        with os.fdopen(os.open(state_path(sid), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as f:
            json.dump(st, f)
        return True
    except OSError:
        return False


def warn_log(action, detail=""):
    args = ["bash", os.path.join(HERE, "warn-log.sh"), "--hook", HOOK_ID, "--action", action, "--heeded", "unknown"]
    if detail:
        args += ["--detail", detail[:78]]
    try:
        subprocess.run(args, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def note(text):
    """Say something to the agent without holding the call: additionalContext is
    what gcc-gh passes on (a systemMessage it drops)."""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))


def main():
    if os.environ.get("GUARD_PR_BODY_OFF") == "1" or os.path.exists(MUTE):
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if (data.get("tool_name") or "") != "Bash":
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if "gh" not in cmd or "pr" not in cmd:
        return 0
    try:
        found, verb, body_all = [], None, ""
        for v, body in pr_posts(cmd, data.get("cwd")):
            f = findings(body)
            if f:
                found += f
                verb = verb or v
                body_all += body
    except Exception:
        return 0   # a bug here must never block a pull request by accident
    if not found:
        return 0
    sid = data.get("session_id")
    st = load(sid)
    digest = hashlib.sha1(body_all.encode("utf-8", "replace")).hexdigest()[:12]
    n = st["seen"].get(digest, 0)
    names = ", ".join(sorted({name for name, _w, _h in found}))
    if n >= MAX_BLOCKS:
        warn_log("soft", "same body sent again: " + names)
        note("PR body check: this body still trips %s but was held once already, so it went through. Fix it in the next edit." % names)
        return 0
    st["seen"][digest] = n + 1
    if not save(sid, st):
        warn_log("soft", "state not kept: " + names)
        note("PR body check: this body trips %s, but the retry state could not be saved, so it went through. Fix it in the next edit." % names)
        return 0
    warn_log("block", names)
    sys.stderr.write(render(verb, found) + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())

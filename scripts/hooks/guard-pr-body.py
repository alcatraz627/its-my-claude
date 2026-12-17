#!/usr/bin/env python3
"""Holds a pull request body that is not in the shape the owner accepts.

Before `gh pr create` or `gh pr edit` sends a body (--body, --body-file, or a
heredoc through $(cat ...)), this reads it and names the lines a reviewer would
bounce off: a Verdict line, the phrases "verification boundary" and "not verified
by hand", a heading that counts sentences, a paragraph hard-wrapped at the editor
margin, and a body for a UI change that shows no image and carries no
`Screenshots: none, <why>` line. The shape itself is the output contract in
skills/pr-description/SKILL.md; ui-pr-screenshot-nudge.sh holds the image rule
too, and the line it accepts as a waiver is accepted here.

A body is refused once, with the offending lines. The same body sent again goes
through with a note, so a false positive cannot lock a session.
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
STATE_DIR = os.environ.get("GUARD_PR_BODY_STATE", "/tmp")
GH = os.environ.get("GUARD_PR_BODY_GH", "gh")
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


# The image rule: a pull request that changes UI files shows what changed.

IMAGE = re.compile(r"!\[[^\]]*\]\(|<img\b|https?://\S+\.(png|jpe?g|gif|webp|svg)\b", re.I)
WAIVER = re.compile(r"screenshots?\s*:\s*(none|pending)\b[\s,.:;(-]+\S", re.I)
UI_SKIP = ("/node_modules/", "/dist/", "/build/", "/.next/", "/vendor/", "/coverage/", "/tests/", "/__tests__/",
           "/fixtures/", "/.claude/output/", "/assets/reports/", "/scratchpad/")
UI_EXT = (".html", ".htm", ".css", ".scss", ".jsx", ".tsx", ".vue", ".svelte")
UI_JS_DIRS = ("/page/", "/pages/", "/public/", "/static/", "/views/", "/components/", "/ui/")


def touches_ui(files):
    """True when any changed file is a page, style or component file (the same
    reading ui-pr-screenshot-nudge.sh uses)."""
    for f in files:
        p = "/" + f
        if any(s in p for s in UI_SKIP) or re.search(r"\.(test|spec|min)\.", p):
            continue
        if p.endswith(UI_EXT):
            return True
        if p.endswith(".js") and any(d in p for d in UI_JS_DIRS):
            return True
    return False


def run(args, cwd):
    try:
        r = subprocess.run(args, cwd=cwd or None, capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def changed_files(verb, words, number, cwd):
    """File names the pull request changes, or None when they cannot be found."""
    if number:
        out = run([GH, "pr", "diff", number, "--name-only"] + repo_flag(words), cwd)
        return out.split() if out is not None else None
    base = None
    for k, w in enumerate(words):
        if w in ("--base", "-B") and k + 1 < len(words):
            base = words[k + 1]
        elif w.startswith("--base="):
            base = w[7:]
    for ref in ([f"origin/{base}", base] if base else []) + ["origin/HEAD", "origin/main", "origin/master", "main", "master"]:
        if run(["git", "rev-parse", "--verify", "--quiet", ref], cwd) is not None:
            out = run(["git", "diff", "--name-only", ref + "...HEAD"], cwd)
            return out.split() if out is not None else None
    return None


def repo_flag(words):
    for k, w in enumerate(words):
        if w in ("-R", "--repo") and k + 1 < len(words):
            return ["-R", words[k + 1]]
    return []


def check_ui_image(body, files):
    if files is None or not touches_ui(files):
        return []
    if IMAGE.search(body) or WAIVER.search(body):
        return []
    return [(0, "the pull request changes UI files and the body has no image link")]


# Reading the command

def pr_posts(cmd, cwd):
    """[(verb, body, files)] for each `gh pr create` or `gh pr edit` that carries a body."""
    parse = shellparse.parse(cmd)
    out = []
    for c in parse.commands:
        if c.name != "gh":
            continue
        sub = shellparse.subcommand_words(c)
        if sub[:2] not in (["pr", "create"], ["pr", "edit"]):
            continue
        verb, words = sub[1], c.words()[1:]
        bodies = [ghp.resolve(v, cwd) for _f, v in ghp.flag_values(words, ghp.BODY_FLAGS)]
        for _f, v in ghp.flag_values(words, ghp.FILE_FLAGS):
            if v == "-":
                bodies += ghp.stdin_bodies(parse)
            else:
                got = ghp.read_file(v, cwd)
                if got is not None:
                    bodies.append(got)
        bodies = [b for b in bodies if b and b.strip()]
        if not bodies:
            continue
        number = None
        if verb == "edit":
            for w in sub[2:]:
                m = re.fullmatch(r"\d+|https://\S+/pull/(\d+)", w)
                if m:
                    number = m.group(1) or w
                    break
        files = changed_files(verb, words, number, cwd)
        out += [(verb, b, files) for b in bodies]
    return out


def findings(body, files):
    """[(rule name, why, [(line, text)])] for every rule the body trips."""
    lines = body.splitlines()
    found = []
    for name, why, check in RULES:
        hits = check(lines)
        if hits:
            found.append((name, why, hits))
    ui = check_ui_image(body, files)
    if ui:
        found.append(("no-image", "UI files changed and no image: add a screenshot of the changed area (light mode, desktop), "
                      "or the line `Screenshots: none, <reason>`. Guide: ~/.claude/conventions/pr-screenshots.md", ui))
    return found


def render(verb, found):
    out = ["PR BODY SHAPE: this body for `gh pr %s` has %d thing%s to fix before it goes up." % (verb, len(found), "" if len(found) == 1 else "s")]
    for name, why, hits in found:
        out.append("- %s: %s" % (name, why))
        for n, t in hits[:MAX_SHOWN]:
            out.append("    line %d: %s" % (n, t.strip()[:100]) if n else "    %s" % t)
        if len(hits) > MAX_SHOWN:
            out.append("    (%d more)" % (len(hits) - MAX_SHOWN))
    out.append("The shape is in ~/.claude/skills/pr-description/SKILL.md. Fix these, then run the same command again; "
               "the same body is let through the second time.")
    return "\n".join(out)


# Once-per-body state, kept per session like guard-gh-prose.

def state_path(sid):
    return os.path.join(STATE_DIR, "claude-prbody-%s.json" % (sid or "unknown")[:8])


def load(sid):
    try:
        with open(state_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"seen": {}}


def save(sid, st):
    try:
        with open(state_path(sid), "w") as f:
            json.dump(st, f)
    except OSError:
        pass


def warn_log(action, detail=""):
    args = ["bash", os.path.join(HERE, "warn-log.sh"), "--hook", HOOK_ID, "--action", action, "--heeded", "unknown"]
    if detail:
        args += ["--detail", detail[:78]]
    try:
        subprocess.run(args, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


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
        posts = pr_posts(cmd, data.get("cwd"))
        found, verb, body_all = [], None, ""
        for v, body, files in posts:
            f = findings(body, files)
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
        print(json.dumps({"systemMessage": "PR body check: this body still trips %s but was held once already, so it went "
                          "through. Fix it in the next edit." % names}))
        return 0
    st["seen"][digest] = n + 1
    save(sid, st)
    warn_log("block", names)
    sys.stderr.write(render(verb, found) + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())

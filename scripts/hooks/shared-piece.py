#!/usr/bin/env python3
"""Notice a screen element built by hand in a project that already has a shared one for it.

Reads a tool call on stdin and prints one line naming the shared piece, how many files use it and where it is
used nearby; prints nothing when the project has no clear favourite. Called by ui-brief-nudge.sh.

"Clear favourite" is counted, never assumed: the shared piece is in at least 5 files, and in three times as many as
the hand-built element. Below that a project mixes the two on purpose. The file that defines a shared piece may use the raw element, because that is its job.
"""
import collections
import json
import os
import re
import subprocess
import sys

LEAST_FILES, LEAST_TIMES = 5, 3
CODE = (".tsx", ".jsx", ".vue", ".svelte")
# what a person calls it: (how it looks built by hand, what a shared one is usually named)
KINDS = {
    "select": (r"<select[\s>]", r"^\w*(Select|Dropdown|Combobox)(V\d+)?$"),
    "button": (r"<button[\s>]", r"^\w*Button(V\d+)?$"),
    "table": (r"<table[\s>]", r"^\w*Table(V\d+)?$"),
    "dialog": (r"<dialog[\s>]|role=[\"']dialog[\"']", r"^\w*(Modal|Dialog)(V\d+)?$"),
    "empty state": (r">\s*(No|Nothing)\s[^<>{}]{2,60}(yet|found|here|to show|available)\b", r"^\w*Empty(State)?\w*$"),
}


def added(tool):
    """The text this call puts in, without what was already there."""
    if "content" in tool:
        return tool["content"] or ""
    pairs = tool.get("edits") or [tool]
    return "\n".join(line for e in pairs for line in (e.get("new_string") or "").splitlines()
                     if line.strip() and line.strip() not in (e.get("old_string") or ""))


def matches(pattern, root):
    """{file: set of matches} across the project's own screen code."""
    globs = [a for end in CODE for a in ("-g", "*" + end)] + ["-g", "!*.test.*", "-g", "!*.spec.*", "-g", "!*.stories.*", "-g", "!.claude/**"]
    p = subprocess.run(["rg", "-o", "--no-heading", "--no-line-number", *globs, "-e", pattern, root], capture_output=True, text=True, timeout=8)
    out = collections.defaultdict(set)
    for line in p.stdout.splitlines():
        file, _, hit = line.partition(":")
        out[file].add(hit)
    return out


def shared_for(kind, file, root):
    """(shared piece, files using it, files with the hand-built one, a nearby use), or None."""
    raw, name = KINDS[kind]
    users = collections.defaultdict(set)
    for f, tags in matches(r"<[A-Z]\w+", root).items():
        for t in tags:
            if re.match(name, t[1:]):
                users[t[1:]].add(f)
    if not users:
        return None
    best = max(users, key=lambda c: len(users[c]))
    by_hand = {f for f in matches(raw, root) if f != file}
    if len(users[best]) < LEAST_FILES or len(users[best]) < LEAST_TIMES * len(by_hand):
        return None
    near = max(users[best] - {file}, key=lambda f: len(os.path.commonprefix([f, file])))
    return best, len(users[best]), len(by_hand), near


def main():
    d = json.load(sys.stdin)
    tool = d.get("tool_input") or {}
    file = tool.get("file_path") or ""
    if not file.endswith(CODE) or re.search(r"\.(test|spec|stories)\.", file):
        return
    text = added(tool)
    kinds = [k for k, (raw, _) in KINDS.items() if re.search(raw, text)]
    if not kinds:
        return
    top = subprocess.run(["git", "-C", os.path.dirname(file), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
    root = top.stdout.strip()
    if top.returncode or not root or root == os.path.expanduser("~"):
        return
    said = []
    for kind in kinds:
        got = shared_for(kind, file, root)
        # A file that defines the shared piece builds it out of the raw element.
        if got and not re.search(r"\b(function|const|class)\s+%s\b" % re.escape(got[0]), text + open_text(file)):
            said.append("a hand-built %s, and this project uses <%s> in %d files (raw in %d). Nearby: %s" % (kind, *got[:3], os.path.relpath(got[3], root)))
    if said:
        print("This edit adds " + "; ".join(said) + ". Use the shared piece. If it does not fit, say why to the owner once, in one line, and carry on.")


def open_text(file):
    try:
        with open(file, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass

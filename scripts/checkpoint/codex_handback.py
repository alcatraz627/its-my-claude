"""Read the seven sections written by the Codex core-dump adapter."""
import os
import re
import sys


HEADINGS = ("Goal", "Changed", "Verified", "State now", "Not done", "Next", "Open questions")


def is_handback(path):
    return re.fullmatch(r"_codex-handback(?:-[^/]+)?\.claude\.md", os.path.basename(path)) is not None


def empty(text):
    value = re.sub(r"^[-*]\s+", "", text.strip()).strip().rstrip(".").lower()
    return value in ("", "none", "-", "—", "n/a", "no open questions")


def sections(text):
    result = {}
    current = None
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif line.startswith("## "):
            current = line[3:].strip()
            result.setdefault(current, [])
            continue
        if current:
            result[current].append(line)
    return {title: "\n".join(lines).strip() for title, lines in result.items()}


if __name__ == "__main__":
    path = sys.argv[1]
    with open(path, encoding="utf-8") as stream:
        found = sections(stream.read())
    missing = [name for name in HEADINGS if name not in found]
    if missing:
        sys.exit("FAIL: missing Codex handback headings: " + ", ".join(missing))
    print("OK: Codex handback contract satisfied: " + path)

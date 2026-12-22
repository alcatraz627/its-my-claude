#!/usr/bin/env python3
"""Reminds the agent, once, that a gcc topic's checks have not been run.

The owner named a topic ("gcc cli best practices"), the agent got the row, changed files
and is about to stop without running any check on it. Guides get opened; checks get skipped.

Stop hook, run by stop-arbiter.py. It never blocks: the note goes in as additionalContext,
which the agent reads and can act on before it finishes. One note per topic per session.
The next Stop records whether a check followed. Guide: ~/.claude/features/gcc-topic.md

Mute: touch ~/.claude/.no-gcc-topic
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
sys.path[:0] = [HERE, os.path.join(HOME, ".claude", "scripts", "hooks"), os.path.join(HOME, ".claude", "scripts", "gcc-topic")]
import hookpop  # noqa: E402
import topics as gcc  # noqa: E402

EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SCRATCH = re.compile(r"^(/private)?/tmp/|^/var/folders/|^/dev/|/scratchpad/")
NOT_CODE = r"^(?!.*\.(md|txt|jsonl?|log|png|jpe?g|csv)$)"
# Commands that only look at, move or mention a check, so its name in them is not a run.
LOOKS = {"rg", "grep", "ls", "cat", "bat", "sed", "head", "tail", "less", "wc", "diff", "find", "fd", "stat", "open", "echo", "printf",
         "git", "gh", "gcc-topic", "claude-ipc", "cp", "mv", "trash", "touch", "chmod"}
QUOTED = re.compile(r"'[^']*[\s|;&][^']*'|\"[^\"]*[\s|;&][^\"]*\"")   # words in quotes, but not a quoted path
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?\n\s*\1\b", re.S)


def calls_since(transcript, since):
    """Every tool call the agent made after the first row was handed over, as (when, tool, its main argument)."""
    out = []
    with open(transcript, errors="replace") as f:
        for line in f:
            if '"tool_use"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("type") != "assistant" or (row.get("timestamp") or "") < since:
                continue
            for b in (row.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    a = b.get("input") or {}
                    out.append((row["timestamp"], b.get("name") or "", a.get("command") or a.get("file_path") or a.get("notebook_path") or json.dumps(a)))
    return out


def written(tool, arg):
    """The files a call changed: an edit's own path, or where a shell command wrote."""
    if tool in EDITS:
        return [arg]
    if tool != "Bash":
        return []
    paths = []
    for part in re.split(r"[\n;|&]+", HEREDOC.sub(r"\2", arg)):
        paths += re.findall(r"(?<![\d&=-])>{1,2}\s*[\"']?([\w~/.@+-]+)", part)
        words = part.split()
        if words and (words[0] in ("tee", "cp", "mv") or re.match(r"\s*sed\s+-i", part)):
            paths.append(words[-1].strip("\"'"))
    return [p for p in paths if "/" in p or "." in p]   # a bare word after ">" is prose far more often than a file


def ran(tool, arg):
    """What a call did that could be a check: a command it ran, a file it read, a browser action."""
    if tool == "Bash":
        parts = re.split(r"[\n;|&]+", QUOTED.sub(" ", HEREDOC.sub(r"\2", arg)))
        return ["Bash " + p.strip() for p in parts if p.split() and p.split()[0] not in LOOKS]
    return ["%s %s" % (tool, arg)] if tool == "Read" or tool.startswith("mcp__") else []


def record(sid, flag, *more):
    subprocess.run(["bash", os.path.join(HOME, ".claude/scripts/hooks/warn-log.sh"), "--hook", "gcc-topic-stop", flag, *more],
                   capture_output=True, env=dict(os.environ, CLAUDE_SESSION_ID=sid))


def main():
    inp = json.load(sys.stdin)
    sid = inp.get("session_id") or ""
    if not sid or os.path.exists(gcc.MUTE) or not hookpop.should_run(sid=sid):
        return
    state = gcc.read_state(sid)
    waiting = {t["id"]: t for t in gcc.load() if (state.get(t["id"]) or {}).get("status") in ("open", "noted")}
    if not waiting:
        return
    calls = calls_since(inp["transcript_path"], min(state[i]["at"] for i in waiting))
    notes, before = [], json.dumps(state)
    for name, topic in waiting.items():
        mine = state[name]
        signs = [c["ran"] for c in topic["check"] if c.get("ran")]
        since = [c[1:] for c in calls if c[0] >= mine["at"]]
        kind = topic.get("files") or NOT_CODE
        first = next((i for i, c in enumerate(since) if any(re.search(kind, p) and not SCRATCH.search(p) for p in written(*c))), None)
        if first is None:
            continue   # nothing changed yet, so nothing is checked yet either
        # A check from before the change says nothing about it.
        if any(re.search(s, t) for s in signs for c in since[first:] for t in ran(*c)):
            if mine["status"] == "noted":
                record(sid, "--heed-of", "gcc-topic-stop:" + sid[:8], "--heeded", "true")
            mine["status"] = "ran"
            gcc.log(sid, "ran", [name])
        elif mine["status"] == "noted":
            record(sid, "--heed-of", "gcc-topic-stop:" + sid[:8], "--heeded", "false")
            mine["status"] = "skipped"
            gcc.log(sid, "skipped", [name])
        elif signs and not inp.get("stop_hook_active"):
            mine["status"] = "noted"
            notes.append(topic)
    if json.dumps(state) != before:
        gcc.write_state(sid, state)
    if not notes:
        return
    gcc.log(sid, "note", [t["id"] for t in notes])
    record(sid, "--action", "nudge", "--detail", ", ".join(t["id"] for t in notes))
    words = "\n".join("gcc::%s: files changed, none of its checks ran: %s" % (t["id"], "; ".join(c["say"] for c in t["check"])) for t in notes)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext":
          "[gcc-topic] %s\nRun the one that fits before you call it done, or say why none does. Said once. Mute: touch ~/.claude/.no-gcc-topic" % words}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass   # a reminder that breaks must never hold a turn
    sys.exit(0)

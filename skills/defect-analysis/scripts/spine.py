"""Reduce a Claude Code transcript to its spine: what the owner typed, what the
agent and its seats said, which tools ran, which images were read, which hooks spoke.

Usage: spine.py <transcript.jsonl> <out.md>
"""
import json
import sys
from collections import Counter

src, out = sys.argv[1], sys.argv[2]
rows = []
tools = Counter()
pending = []
images = []
stats = Counter()
seen_owner = set()
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
NOISE = ("<system-reminder>", "<task-notification>", "<local-command", "Caveat:", "[Request interrupted")


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def flush(ts):
    global pending, images
    if pending:
        line = ", ".join(f"{n}x{c}" for n, c in Counter(pending).most_common())
        if images:
            line += " | images read: " + ", ".join(images[:12])
        rows.append(("tools", ts, line))
        pending, images = [], []


def speaker(text):
    t = text.lstrip()
    if not t or t.startswith(NOISE):
        return None
    if "<teammate-message" in t[:400] or t.startswith("Another Claude session sent"):
        return "seat"
    return "owner"


def add_owner(ts, text):
    key = text.strip()[:200]
    if key in seen_owner:
        return
    seen_owner.add(key)
    flush(ts)
    rows.append(("owner", ts, text.strip()))
    stats["owner"] += 1


with open(src, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("isSidechain"):
            continue
        kind = rec.get("type")
        ts = (rec.get("timestamp") or "")[:16]
        msg = rec.get("message") or {}
        if kind == "queue-operation" and rec.get("operation") == "enqueue":
            text = rec.get("content") or ""
            if isinstance(text, str) and speaker(text) == "owner":
                add_owner(ts + " (typed mid-turn)", text)
        elif kind == "user":
            content = msg.get("content")
            text = text_of(content)
            only_result = isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content
            ) and not text.strip()
            if only_result or rec.get("isMeta"):
                continue
            who = speaker(text)
            if who == "owner":
                add_owner(ts, text)
            elif who == "seat":
                flush(ts)
                rows.append(("seat", ts, text.strip()[:1500]))
                stats["seat"] += 1
        elif kind == "assistant":
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    flush(ts)
                    rows.append(("agent", ts, block["text"].strip()))
                    stats["agent"] += 1
                elif block.get("type") == "tool_use":
                    name = block.get("name", "?")
                    tools[name] += 1
                    pending.append(name)
                    path = str((block.get("input") or {}).get("file_path", ""))
                    if name == "Read" and path.lower().endswith(IMAGE_EXT):
                        images.append(path.rsplit("/", 1)[-1])
        elif kind == "attachment":
            att = rec.get("attachment") or {}
            atype = str(att.get("type", ""))
            if "hook" in atype and ("block" in atype or "error" in atype):
                body = att.get("blockingError") or att.get("content") or att.get("stderr") or ""
                if isinstance(body, dict):
                    body = body.get("blockingError") or json.dumps(body)
                flush(ts)
                rows.append(("hook", ts, f"{att.get('hookName', atype)}: {str(body)[:300]}"))
                stats["hook_blocks"] += 1

with open(out, "w", encoding="utf-8") as fh:
    fh.write(f"# Spine of {src.rsplit('/', 1)[-1]}\n\n")
    for kind, ts, body in rows:
        if kind == "tools":
            fh.write(f"_tools: {body}_\n\n")
        else:
            fh.write(f"## {kind} {ts}\n\n{body}\n\n")

chars = sum(len(b) for _, _, b in rows)
print(json.dumps({"stats": stats, "top_tools": tools.most_common(6), "est_tokens": chars // 4}))

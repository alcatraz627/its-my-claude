"""Rebuilds the moment before an owner complaint, so a patch can be replayed against it.

Finds the owner message holding QUOTE, takes the agent turn that came before it
(its reply text and tool calls), and writes what a hook would have been handed at
that point:

  <out>/transcript-before.jsonl   the transcript cut just before the complaint
  <out>/stop-event.json           the Stop hook input for the end of that turn
  <out>/tool-events.jsonl         one PreToolUse input per tool call of that turn
  <out>/turn.md                   the turn as text, for a seat replay or a person

  moment.py TRANSCRIPT.jsonl --quote "owner words" --out DIR [--turns-back N]

--turns-back 1 (default) takes the agent turn right before the complaint; 2 takes
the one before that, for a complaint about earlier work. Exit 1 when the quote is
not found.
"""
import argparse
import json
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("transcript")
ap.add_argument("--quote", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--turns-back", type=int, default=1)
args = ap.parse_args()

NOISE = ("<system-reminder>", "<task-notification>", "<local-command", "Caveat:", "[Request interrupted")


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(
        b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"
    )


def owner_text(rec):
    if rec.get("isSidechain") or rec.get("isMeta"):
        return ""
    if rec.get("type") == "queue-operation" and rec.get("operation") == "enqueue":
        text = rec.get("content") or ""
        return text if isinstance(text, str) else ""
    if rec.get("type") != "user":
        return ""
    text = text_of((rec.get("message") or {}).get("content")).strip()
    if not text or text.startswith(NOISE) or "<teammate-message" in text[:400]:
        return ""
    return text


lines = open(args.transcript, encoding="utf-8", errors="replace").read().split("\n")
recs = []
for raw in lines:
    try:
        recs.append(json.loads(raw))
    except ValueError:
        recs.append({})

want = " ".join(args.quote.split())
hit = next(
    (i for i, r in enumerate(recs) if want and want in " ".join(owner_text(r).split())), None
)
if hit is None:
    print("quote not found in an owner message", file=sys.stderr)
    sys.exit(1)

# Owner messages before the complaint mark where each agent turn starts.
starts = [i for i in range(hit) if owner_text(recs[i])]
if len(starts) < args.turns_back:
    print("not enough earlier turns", file=sys.stderr)
    sys.exit(1)
begin = starts[-args.turns_back]
end = starts[-args.turns_back + 1] if args.turns_back > 1 else hit

reply, calls = [], []
for r in recs[begin:end]:
    if r.get("type") != "assistant" or r.get("isSidechain"):
        continue
    for block in (r.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and block.get("text", "").strip():
            reply.append(block["text"].strip())
        elif block.get("type") == "tool_use":
            calls.append({"name": block.get("name"), "input": block.get("input") or {}})

os.makedirs(args.out, exist_ok=True)
before = os.path.join(args.out, "transcript-before.jsonl")
with open(before, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines[:end]) + "\n")

sid = next((r.get("sessionId") for r in recs if r.get("sessionId")), "")
cwd = next((r.get("cwd") for r in recs if r.get("cwd")), "")
base = {"session_id": sid, "transcript_path": before, "cwd": cwd}
json.dump(
    {**base, "hook_event_name": "Stop", "stop_hook_active": False},
    open(os.path.join(args.out, "stop-event.json"), "w"),
    indent=1,
)
with open(os.path.join(args.out, "tool-events.jsonl"), "w", encoding="utf-8") as fh:
    for call in calls:
        fh.write(
            json.dumps(
                {**base, "hook_event_name": "PreToolUse", "tool_name": call["name"], "tool_input": call["input"]}
            )
            + "\n"
        )
with open(os.path.join(args.out, "turn.md"), "w", encoding="utf-8") as fh:
    fh.write("## The owner asked\n\n" + owner_text(recs[begin]) + "\n\n")
    fh.write("## Tools the agent ran\n\n" + ", ".join(c["name"] or "?" for c in calls) + "\n\n")
    fh.write("## The agent replied\n\n" + "\n\n".join(reply) + "\n\n")
    fh.write("## The owner then said\n\n" + owner_text(recs[hit]) + "\n")

print(
    json.dumps(
        {
            "complaint_line": hit + 1,
            "turn_lines": [begin + 1, end],
            "tool_calls": len(calls),
            "reply_chars": sum(len(t) for t in reply),
            "out": args.out,
        }
    )
)

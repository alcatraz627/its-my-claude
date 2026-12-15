---
name: pin-for-dream
description: Pin a structured insight from the current Claude Code session so it reaches the improvement backlog. Auto-gathers session context (cwd, recent files touched, transcript path), writes one PinEvent to ~/.claude/pinned/events.jsonl via `i-dream pin add --from-json -`, and files a matching proposal with propose.sh, because no dream pass reads pins since the 2026-09-18 retirement. Use when the user (or you) notices a non-obvious pattern, a bug whose root cause spans files, or a tradeoff that should propagate to future decisions.
allowed-tools: Bash, Read
user-invocable: true
argument-hint: "[brief description of the insight]"
---

# /pin-for-dream: pin a session insight so it reaches the backlog

Since the scheduled dream pass was retired (2026-09-18), nothing reads
`pinned/events.jsonl` on its own: a pin alone decays unread after about two
weeks. Step 5 files the same insight as a proposal, which the backlog triage
and the monthly i-dream audit do read. Keep the pin too; it is the structured
record if a dream pass ever returns.

## When to invoke

- User asks "pin this", "remember this for next dream", "/pin-for-dream …"
- You notice a non-obvious pattern mid-session that's worth examining
  outside the current scope (don't derail the current task, just pin it).
- A discovery surfaces that would inform future decisions (architectural
  tradeoff, common pitfall, "we keep doing X, should we have a rule?").

If `$ARGUMENTS` is empty, ask the user once: "What's the insight to pin?"
Then proceed.

## Steps

### 1. Gather session context

Collect what you can. None of these are strictly required, but more is
better:

- **Session id**: `$CLAUDE_SESSION_ID` env var, or extract from the
  current transcript path.
- **Transcript path**: `$CLAUDE_TRANSCRIPT_PATH` env var, OR
  `bash` `ls -t ~/.claude/projects/*/<session-id-prefix>*.jsonl | head -1`
  if you know the session id.
- **cwd**: `pwd`.
- **Recent files touched**: scan the project's `.claude/wal.jsonl` (if
  it exists) for the last 10 `action` entries with `target` fields, OR
  use your own memory of which files you Read/Edit/Wrote in this session.

### 2. Decide framing

Default `framing=investigate`. Override only if the user explicitly says:

- "monitor for repeats" → `framing=monitor`
- "this is a graduation candidate" / "promote this to a rule" →
  `framing=graduate`
- "just a note for context" → `framing=note`

### 3. Build the PinEvent JSON

```json
{
  "id": "",
  "ts": "",
  "pinned_from": {
    "session_id": "<session-id-or-null>",
    "transcript_path": "<absolute-path-or-null>",
    "cwd": "<absolute-cwd>"
  },
  "text": "<$ARGUMENTS or asked text>",
  "context": {
    "files": [
      {"path": "<path>", "line_range": [<a>, <b>]}
    ],
    "related_slugs": [],
    "related_paths_at_time": []
  },
  "framing": "investigate",
  "tool_signatures": [],
  "decay": {
    "cycles_remaining": 2,
    "first_seen_cycle": null,
    "archived_at": null
  }
}
```

`id` + `ts` are intentionally empty. The CLI regenerates them. Leave
fields you couldn't gather as `null` or empty arrays.

### 4. Pipe to the CLI

```bash
echo '<json>' | i-dream pin add --from-json
```

Capture stdout. It'll be the assigned pin id (e.g. `pin-20260517170135-6f`).

### 5. File it to the backlog

```bash
bash ~/.claude/scripts/propose.sh add \
  --title "<the insight in under 80 chars>" \
  --body "<the pin text, then 'pin: <id>' and the referenced file paths>" \
  --category other --effort small --tier minor \
  --project "<repo basename of cwd>" --tags "pinned <framing>"
```

Capture the proposal id it prints.

### 6. Confirm to the user

Close with the two boxes drawn from the stored records, pasted into the reply
in one code fence with the lines under them:

```bash
python3 ~/.claude/scripts/box/record-box.py <pin id>
python3 ~/.claude/scripts/box/record-box.py <prop id>
```

(Two Bash calls, one per id.) If anything in steps 1-5 failed gracefully, say
what was missing in one line under the boxes (e.g. `degraded: no transcript
path; pinned without it`).

## Tagging the whole session instead

When the ask is "this session is worth a look" and there is no single insight
to write down, tag the session. One command, and no proposal (steps 1 to 5 do
not apply):

```bash
i-dream pin add --session --trait <kind> --priority low|normal|high "<why, in one line>"
```

`--trait` names the kind of session in a word or two (`correction-loop`,
`scope-drift`); leave it out when none fits. It tags the session it runs in;
`--session-id ID` names another. It refuses when that session has no
transcript. Only the owner decides that a session is worth a read: tag on
their words, never to flag your own session unasked.

## When NOT to invoke

- Routine reminders the user could write to a TODO ("/pin-for-dream:
  finish the lint fix", too small)
- Things that belong in `/atone` (a mistake just happened) or `/affirm`
  (a good behavior just happened). Those have their own skills with
  proper schemas
- One-off questions ("what does X mean?"). Pinning these creates noise
  in the backlog

## Tone

Single short confirmation, no preamble. The pin event itself is the
artifact, don't summarize it in conversation.

---
brief: "The owner's messages to every agent: saved ones each session hears once until they end, and one-offs for the sessions running now. Written in Switchboard or the owner's terminal, never by an agent."
triggers:
  - tool:notices.py
  - topic:owner-message
  - phrase:"[owner message]"
  - phrase:"tell all agents"
related: [features/leans.md, features/leftovers.md, skills/ipc/SKILL.md]
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 90
---

# Messages to every agent

The owner writes one message and every session hears it once, in the owner's words.

| Kind | Who hears it | Ends |
|---|---|---|
| Saved | every session running now, and every one started later | at the time the owner sets, or when they remove it |
| One-off (`--now`) | the sessions running when it was sent, not one opened again later | after 2 days, or the time set |

## If you hear an `[owner message]` line

It is the owner speaking, so follow it like something they typed to you. No reply is expected. What they say in your own conversation wins. You cannot write or remove one.

## When a session hears it

| Moment | Through |
|---|---|
| It starts, or resumes without having heard it | `sessionstart-inject.sh` runs `scripts/pol/notices-inject.sh` |
| The owner's next message | `hinters/27-notices.sh` |
| In the middle of a turn, after the list changed | `session-mgmt/heartbeat.sh`, on the next tool call |

A `/clear` starts a new session, so it hears the saved ones again. Sub-agents and Codex sessions do not hear them.

## Which tool

| Need | Use |
|---|---|
| The owner, to every agent | this |
| An agent told to pass the owner's words to all running sessions | `scripts/group/tell-all.sh --owner` |
| An agent to one session | `claude-ipc send` |

An agent tells other sessions something only when the owner asked it to (owner, 2026-12-22).

## Writing one (the owner)

```bash
python3 ~/.claude/scripts/pol/notices.py add "Builds go to the Pi this week." --for 5d
python3 ~/.claude/scripts/pol/notices.py add "Wrap up in 45 minutes." --now
python3 ~/.claude/scripts/pol/notices.py list
python3 ~/.claude/scripts/pol/notices.py remove ID
```

Store: `~/.claude/policy/notices.json`, never in git. `json` prints the rows with `live` and how many sessions `heard` each. Mute: `touch ~/.claude/.no-notices`. Tests: `python3 ~/.claude/scripts/pol/notices.test.py`

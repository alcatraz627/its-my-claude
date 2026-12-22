---
name: away
description: The owner says they are stepping away, roughly or exactly ("back in 2h", "done for today", "back after dinner, maybe"). Records it so the session finishes its own work, writes one checkpoint, and halts. Never stops work in progress, and never promises to keep the session warm. Use for /away, or when the owner mentions stepping away.
allowed-tools: Bash
user-invocable: true
argument-hint: "[3h | 90m | 21:30 | tonight | done | soon | hibernate | free text]"
---

# /away: the owner is stepping away

**Do not stop what you are doing.** Record it in one command and carry on with your work
exactly as before. If the session was idle, reply in one line.

**Before they go, one short list of what only they can do.** Look for: a login the work needs that ends
before they are back (`vg auth` prints when, for Google Cloud work), an approval or sign-in the next steps
will hit, a pull request waiting on their merge. Print at most three rows, each with its exact command, as
the first lines of the reply. With nothing to do, say nothing about it.

What happens next is fixed (owner, 2026-12-06):

1. You finish your own unblocked work.
2. Keep-warm asks for one checkpoint once that work is done.
3. The session halts. Nothing keeps it warm after the checkpoint.

The return time does not change that plan. It goes into the checkpoint, so the owner's next
session knows when they meant to be back.

Turn what the owner said into one of these:

| They said | Run |
|---|---|
| A time: "3h", "90m", "21:30" | `python3 ~/.claude/scripts/keepwarm/keepwarm.py away 3h "why"` |
| Something vague: "back after dinner, maybe", "tonight" | pick a time and add `--soft`: `... away 2h --soft "after dinner"` |
| "done", "that's it for today" | `... away done "why"` |
| "soon", or no real idea | `... away soon` (no plan recorded; the default rules apply) |
| Wait for the 5h usage reset, then carry on | `... away hibernate "why"` (the one case that resumes work) |

Tell the owner the `plan:` line the command prints, word for word. Never say you will keep
the session warm until their time.

`python3 ~/.claude/scripts/keepwarm/keepwarm.py plan` prints what the next keep-warm check
would do and why. How it fits together: `~/.claude/features/keepwarm.md`.

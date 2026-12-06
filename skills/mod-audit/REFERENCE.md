---
reader: an agent running /mod-audit, or the owner looking back at how the first one was done
---

# How the first mod audit was run (6 Dec 2026)

The two reports this skill comes from are the worked examples. Read them before running a new audit:

- `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261206-2200-mod-candidates/survey.md`: which hooks could move into mods, with the reasons some could not.
- `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261206-2330-gcc-wide-audit/audit.md`: mod candidates ranked, the /hub proposal, improvements per system, and section 4, the method in full.

## What paid off

The mod logs, the pruning reports, live read-only queries (`claude-ipc asks --all --json`, frontdesk `GET /api/waiting`), and `jq` group-bys on the `kind` field. Comparing the auditing seat's own context against what the mods claim to do found the biggest question (do sub-agent seats get the mods?) at no cost.

## What wasted time

- Listing `~/.claude/assets/reports/` prints hundreds of folders. Use `fd -d 1 <date prefix>`.
- Reading the Switchboard guide in full. Its hover card, Now page, Approvals section and tab table were enough.
- Counting by `hook_id` and `action` before `kind`: heed rows look like a logging bug.
- `ta query --match` does not read tool inputs, so it cannot count Bash edits. A control query shows this quickly.
- Pipes are blocked by the one-command rule. Redirect to a file or use `jq` alone.

## Rulings that shape any new audit

- Keep the guard beside a new mod for a canary week, then judge both at the weekly review ("Then lets have both the mod and the guard", 6 Dec).
- Hooks that block regularly on a hint of something are unwanted; hooks that guard something genuinely banned stay (7 Dec).
- Mods load at session start through `CLAUDE_CODE_PLUGIN_DIRS`, so a session cannot judge a mod it started before.

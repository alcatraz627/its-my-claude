---
name: mod-audit
description: Audits a system for improvements and for hooks worth promoting into Claude Code mods, ranked by owner value with evidence. Archival method from the 6 Dec 2026 gcc audit; run rarely. Not for building a mod (see conventions/mods-handbook.md).
allowed-tools: Read, Write, Bash, Grep, Glob, Agent
user-invocable: true
argument-hint: "<system root, e.g. ~/.claude or ~/Code/Claude/claude-ipc>"
metadata:
  maturity: prototype
---

## Brief

Finds what a system should change and which of its hooks would work better as a mod (a change to Claude Code itself: a tool description, an attachment, a band, a status line). Output is one ranked report with a file:line or a live reading behind every row. The full method, with what paid off and what wasted time, is in `REFERENCE.md`.

## Steps

1. **Read the record before the code.** The mod docs (`~/.claude/features/gcc-mods.md`, `~/.claude/conventions/mods-handbook.md`), past audits, and the pruning reports for anything removed before. Removed features carry the defects a new proposal must avoid.
2. **Read the mod logs** in `~/.claude/logs/mods/`. The probe mod's log answers which attachments and texts reach the model.
3. **Count with jq, grouped by `kind` first,** over `~/.claude/hooks/warn-events.jsonl` and `~/.claude/ledger/plug-events.jsonl`. Heed rows double the counts otherwise.
4. **Probe live state read-only** (ipc asks, service APIs, `git status`). One live reading beats a page of docs.
5. **Rank** each candidate: owner pain, how often it fires, whether it adds a block or a prompt (the owner does not want hooks that block regularly on a hint), and cost. A hook becomes a mod only when the mod removes the hook's cost; keep the guard beside it for a canary week.
6. **Mark the unverified** plainly, and test a coverage claim (do seats get the mods?) in a fresh session before acting on it, since mods load at session start.
7. **Write the report** to `<project>/.claude/output/<YYYYMMDD-HHMM>-mod-audit/audit.md`: answer in six lines, ranked mod candidates, improvements per system, and how the audit was run.

A Sonnet seat can run steps 1 to 4; the ranking and the canary picks stay with the main agent.

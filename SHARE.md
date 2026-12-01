# Sharing pieces of this config

Each section below is one capability you can hand to another person or agent.
Send the link to the section (its heading anchor), or paste the section itself.
The agent on the other side gets what to fetch, in order, and what it needs.

Two kinds of copy exist for most capabilities:

- **Self-contained**: a skill from the `gcc-chat` plugin. It is written for any
  chat or agent, with no local paths, no scripts it cannot run and no private
  vocabulary. Send this one by default.
- **Full source**: the files this config runs on. They assume this machine's
  folders, hooks and scripts, so the receiving agent should adapt them, not copy
  them. Send [ADOPT.md](ADOPT.md) with them: it tells an agent how to adapt
  pieces of this repo to its own setup.

Raw links fetch clean text, which is what an agent wants. A folder link opens
the folder on GitHub, for a skill that has reference files beside it.

| Capability | Self-contained copy | Section |
|---|---|---|
| Plain writing, no AI tells | yes | [writing](#plain-writing) |
| Technical docs: README, RCA, ADR, changelog | yes | [docs](#technical-docs) |
| Google Doc publishing | yes | [gdoc](#google-doc-publishing) |
| PR descriptions | yes | [pr](#pr-descriptions) |
| Checkpoint and resume across sessions | yes | [handoff](#checkpoint-and-resume) |
| Keep-warm for idle sessions | no | [keep-warm](#keep-warm) |
| Calling work done: verification discipline | yes | [done](#calling-work-done) |
| Code review, skeptical and adversarial | yes | [review](#code-review) |
| Batching decisions for a person | yes | [decisions](#batching-decisions) |
| Learning from mistakes | yes | [ledger](#learning-from-mistakes) |
| Briefing another agent | yes | [brief](#briefing-another-agent) |
| Planning a code change | yes | [plan](#planning-a-code-change) |
| UI: brief, critique, mocks | yes | [ui](#ui-work) |
| CLI and TUI design | yes | [cli](#cli-and-tui-design) |
| Core behaviour rules, starter set | partly | [rules](#core-behaviour-rules) |
| The whole chat setup | yes | [chat](#the-whole-chat-setup) |

---

## Plain writing

Writing for people with no AI tells, plus a checker script that flags them.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/plain-writing/SKILL.md), [folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/plain-writing) (the checker is in `scripts/`, pure Python, runs anywhere)
- Full source: [doc-writing.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/doc-writing.md), [language-quality.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/language-quality.md), [slop-words.txt](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/style/slop-words.txt)
- Needs: nothing for the self-contained copy.

## Technical docs

Templates and structure for READMEs, RCAs, ADRs, changelogs and reference docs.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/write-docs/SKILL.md), [folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/write-docs) (templates in `references/`)
- Full source: [skills/write-docs](https://github.com/alcatraz627/its-my-claude/tree/main/skills/write-docs)
- Needs: nothing for the self-contained copy.

## Google Doc publishing

House rules for turning markdown into a Google Doc: title block, Notes section, structure, look.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/gdoc/SKILL.md), [doc-look.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/gdoc/references/doc-look.md)
- Full source: [skills/gdoc](https://github.com/alcatraz627/its-my-claude/tree/main/skills/gdoc)
- Needs: the self-contained copy needs Google Docs or Drive access (a connector). The full source drives `gcloud` and local scripts.

## PR descriptions

A PR body written from the real diff, with a behaviour inventory first.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/pr-description/SKILL.md)
- Full source: [skills/pr-description](https://github.com/alcatraz627/its-my-claude/tree/main/skills/pr-description)
- Needs: the diff.

## Checkpoint and resume

A resume contract that carries a long job across a context reset or into a new chat, keeping constraints and approvals word for word.

- Self-contained: [handoff SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/handoff/SKILL.md) (write and resume in one skill)
- Full source: [core-dump](https://github.com/alcatraz627/its-my-claude/tree/main/skills/core-dump), [catchup](https://github.com/alcatraz627/its-my-claude/tree/main/skills/catchup)
- Needs: the full source writes into a local checkpoint index and runs local scripts. Adapt with ADOPT.md, or send the self-contained copy.

## Keep-warm

Keeps an idle Claude Code session's prompt cache warm while you are away, and writes a checkpoint before it stops. Claude Code only.

- No self-contained copy. It runs on hooks.
- Full source: [keepwarm.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/features/keepwarm.md) (read first: the decision rules and the break-even math), [keepwarm.py](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/scripts/keepwarm/keepwarm.py), [return_model.py](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/scripts/keepwarm/return_model.py)
- Needs: four Claude Code hooks (SessionStart, UserPromptSubmit, Stop, and an idle waiter), a checkpoint command for the dump wake (the checkpoint section above), and `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` if auto-compact is not at the default. The usage-window, busy-session and task checks call other local scripts and switch off quietly when those are missing. Not tested outside this machine.

## Calling work done

Checks before saying done: does it run, did what worked survive, is it what was asked, with every skip named.

- Self-contained: [done-check](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/done-check/SKILL.md), [house-rules](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/house-rules/SKILL.md)
- Full source: [exercise-based-verification.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/rules/exercise-based-verification.md), [skills/validate](https://github.com/alcatraz627/its-my-claude/tree/main/skills/validate)
- Needs: nothing for the self-contained copies.

## Code review

A grounded skeptical review, an adversarial mode for work already called done, and a packet for a fresh reviewer.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/skeptical-review/SKILL.md), [folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/skeptical-review)
- Full source: [skeptical-review](https://github.com/alcatraz627/its-my-claude/tree/main/skills/skeptical-review), [adversarial-review](https://github.com/alcatraz627/its-my-claude/tree/main/skills/adversarial-review)
- Needs: the code or diff.

## Batching decisions

Turning many questions for a person into one pass: confident picks applied, open calls drafted, an HTML decision page above three picks.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/decisions/SKILL.md), [folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/decisions) (page template in `references/`)
- Full source: [skills/decision-wizard](https://github.com/alcatraz627/its-my-claude/tree/main/skills/decision-wizard)
- Needs: nothing for the self-contained copy. The full source serves pages from a local server.

## Learning from mistakes

Recording a correction with severity and a precheck, counting repeats, and turning a third repeat into a standing rule.

- Self-contained: [ledger SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/ledger/SKILL.md), plus the [Project template](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/project-template) that holds the log
- Full source: [skills/atone](https://github.com/alcatraz627/its-my-claude/tree/main/skills/atone)
- Needs: the full source writes to a local append-only store through a script.

## Briefing another agent

A brief another agent can act on without coming back with questions: scope, stop condition, output path, goal line, acceptance rows.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/agent-brief/SKILL.md)
- Full source: [subagent-dispatch-prompt.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/rules/subagent-dispatch-prompt.md), [skills/subagent](https://github.com/alcatraz627/its-my-claude/tree/main/skills/subagent)
- Needs: nothing.

## Planning a code change

A plan where every step has a runnable check behind it, and "no build" is a valid answer.

- Self-contained: [SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/change-plan/SKILL.md)
- Full source: [skills/build-change](https://github.com/alcatraz627/its-my-claude/tree/main/skills/build-change)
- Needs: the codebase.

## UI work

The steps before building a page, a critique against 20 known bug classes, and clickable mocks.

- Self-contained: [design-reference folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/design-reference) (start with `references/ui-brief.md`), [ui-critique folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/ui-critique), [mock-app SKILL.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/mock-app/SKILL.md)
- Full source: [ui-brief.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/ui-brief.md), [visual-design.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/visual-design.md)
- Needs: screenshots or a running page for the critique.

## CLI and TUI design

Help text, output, pickers and the traps that make terminal tools hang or lie.

- Self-contained: [tool-design folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/tool-design)
- Full source: [cli-help-design.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/cli-help-design.md), [tui-handbook.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/conventions/tui-handbook.md)
- Needs: the full TUI handbook assumes a local helper library. The self-contained copy keeps only the parts that need nothing.

## Core behaviour rules

The rules with the most effect on agent quality: run it before calling it done, cite the code before claiming how it works, search the whole tree before claiming absence.

- Start with the shortlist in [ADOPT.md](ADOPT.md) ("Starter shortlist"). Each row links one rule file.
- Self-contained, condensed: [house-rules](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/skills/house-rules/SKILL.md), [code-rules folder](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app/skills/code-rules)
- Needs: some rules name hooks that enforce them. The rule text stands alone; the hooks are optional.

## The whole chat setup

All of the above as one claude.ai plugin, plus profile instructions.

- [Plugin README](https://github.com/alcatraz627/its-my-claude/tree/main/adapters/claude-app): install steps, the skill list by family.
- [profile-instructions.md](https://raw.githubusercontent.com/alcatraz627/its-my-claude/main/adapters/claude-app/profile-instructions.md): the always-on preferences block.
- Needs: a claude.ai account. In Claude Code: `/plugin install gcc-chat --marketplace alcatraz627/its-my-claude`.

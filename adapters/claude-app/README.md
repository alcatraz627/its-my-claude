# gcc-chat: this config for claude.ai chat

A plugin carrying the parts of this config that work without local scripts,
for claude.ai on the web, the desktop app's chat, and Claude Code. It holds
skills, a few small scripts that run in the chat code sandbox, and a Project
template for the things that must outlast one chat. Claude loads each skill
when a conversation matches its description, or you pick one from the `/` menu.

The skills are grouped by what you are doing. "Loads when" is in the words
you would type.

**Keep the state across chats**

| Skill | Loads when | Source in this repo |
|---|---|---|
| `handoff` | "Start a new chat", "continue this later", "this chat is getting long" | `skills/core-dump/`, `skills/catchup/` |
| `ledger` | "You got that wrong again", "note this for the future", or praise for a good call | `skills/atone/`, `skills/affirm/`, `personas/juror.md` |
| `callouts` | You point out a defect in a review and want it to stay fixed | `skills/callouts/` |
| `done-check` | "Is it done", "can I ship this", "ready to merge" | `skills/validate/` |

**Decide and plan**

| Skill | Loads when | Source in this repo |
|---|---|---|
| `decisions` | "What now", "what do you need from me", several open questions at once | `skills/decision-wizard/`, `skills/gated-plan/`, `skills/recommend/` |
| `intake` | "That's not what I asked", or a request that names one example of a bigger class | `skills/intake/` |
| `change-plan` | "How should I implement this", planning a backend, refactor or script change | `skills/build-change/` |
| `council` | An architecture or "should we A or B" decision | `skills/magi/`, `personas/` strategic lenses |
| `agent-brief` | Handing work to Claude Code, Codex or a person | `skills/subagent/`, `rules/subagent-dispatch-prompt.md` |
| `probe` | A fix did not work or a cause is still a guess | `skills/probe/` |
| `arch-qa` | "How does X work" in a codebase you paste or connect | `skills/arch-qa/` |
| `quiz` | Understanding something Claude built for you | `skills/quiz/` |

**Review**

| Skill | Loads when | Source in this repo |
|---|---|---|
| `skeptical-review` | Reviewing code, a diff, or work someone called done; a fresh-chat review packet | `skills/skeptical-review/`, `skills/adversarial-review/` |
| `doc-review-panel` | Reviewing a doc as engineer, product reader and on-call reader | `personas/` greybeard, translator, pager-holder |
| `ui-critique` | Critiquing or comparing UI screenshots, 20 known bug classes | `skills/ui-gripe/`, `designer-reviewer/`, `ui-categorical-check/` |

**Write**

| Skill | Loads when | Source in this repo |
|---|---|---|
| `plain-writing` | Drafting or cleaning up prose; runs the prose checker in the sandbox | `conventions/doc-writing.md`, `scripts/style/prose-lint.py` |
| `write-docs` | A README, RCA, ADR, changelog, reference doc or Word-style doc | `skills/write-docs/`, `skills/readme/` |
| `pr-description` | Writing a PR body from a real diff | `skills/pr-description/` |
| `feature-doc-set` | The doc set for a feature PR | `skills/feature-doc-set/` |
| `file-gh-issue` | Filing a small GitHub issue through the connector | `skills/file-gh-issue/` |
| `gdoc` | House rules on top of the built-in Google Docs tools | `skills/gdoc/` |
| `html-report` | A styled HTML report or PDF from markdown or findings | `skills/create-report/`, `skills/generate-pdf/` |
| `deck` | An HTML slide deck with presenter notes | `skills/deck/` |
| `diagrams` | Explaining a flow, architecture or state machine | `conventions/ascii-diagrams.md` |

**Make and design**

| Skill | Loads when | Source in this repo |
|---|---|---|
| `design-reference` | Before building or restyling a surface; holds the UI brief | `conventions/ui-brief.md`, `visual-design.md`, `ui-charter.md` |
| `mock-app` | A clickable HTML mock, or variants side by side | `skills/mock-app/`, `conventions/animation-guide.md` |
| `svg` | An icon, logo, diagram or animated README banner as SVG | `skills/svg/` |
| `tool-design` | Designing a CLI, TUI, small dashboard or agent-driven tool | `conventions/cli-help-design.md`, `tui-handbook.md` |
| `persona` | "Think like a data engineer", or another named working mode | `personas/` |
| `code-rules` | Writing or changing code: comments, tests, sizing, errors, git | 20 rules from `rules/` |
| `house-rules` | Stating how something works, writing through a connector, answering pushback | `rules/`, condensed |
| `skill-craft` | Writing or fixing a skill for this plugin | `skills/create-skill/`, `skills/improve-skill/` |

`INVENTORY.md` lists every rule, guide, skill and persona in this repo with
where it landed or why it stayed out. `SOURCES.tsv` records which source files
each skill was condensed from.

Rules about how answers are shaped (answer first, intent over wording, no
needless halts) are not here. They live in the claude.ai profile Instructions,
which load into every conversation already. The paste-ready text, including a
table that maps your phrases to these skills, is in `profile-instructions.md`.

## Install

1. Open [claude.ai/customize/plugins](https://claude.ai/customize/plugins).
2. Select **Add**, then **Add marketplace**, and enter `alcatraz627/its-my-claude`.
3. Find `gcc-chat` in the list and select **Add**.
4. Turn on **Sync automatically** for the marketplace, so pushes to `main`
   reach your account without another step.
5. Optional: create a claude.ai Project from `project-template/` for the
   ledger, callouts, design rulings and the latest handoff. Its README says how.

In Claude Code it is one command:

```
/plugin install gcc-chat --marketplace alcatraz627/its-my-claude
```

To check it worked, start a new chat, type `/`, then `gcc-chat`. All 32
skills should be listed.

## Turn it off

**Customize > Plugins > gcc-chat**, then the **Disable plugin** toggle. That
applies to your whole account, not one surface.

## Change it

Edit a `SKILL.md` here and push to `main`. Keep each `description` at 200
characters or fewer, because claude.ai cuts longer ones, and each body at 160
lines or fewer. Check the plugin before pushing:

```bash
claude plugin validate .
python3 adapters/claude-app/maint/drift-check.py
```

Run both from the repo root. The second reports skills whose sources changed
since they were last reviewed, sources with no INVENTORY row, descriptions over
the limit, any mention of the local config, and any link in the repo's
`SHARE.md` that points at a file not in the repo or a heading that does not exist. After reading a source change
and porting it (or deciding no chat change is needed), record it with
`drift-check.py ack <skill>`. It also scans for private names listed in
`~/.config/gcc-chat/deny.txt`, a file kept outside this public repo on purpose.

A skill that needs `~/.claude/scripts/`, a local port or a Mac-only tool does
not belong here, because chat cannot run it. A pure-Python script that runs in
the chat sandbox may ship in the skill's `scripts/` folder.

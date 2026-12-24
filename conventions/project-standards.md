---
brief: Which of the owner's standards a project falls under, and how to check it. A base layer every repo meets (README with a banner, AGENTS.md, CHANGELOG, LICENSE, one version, docs, tests that bite), type layers on top (Mac menu bar app, CLI or TUI tool, Android, web, service), and one command that detects the layers and audits a repo or every repo of a type. The standard is a floor, not a ceiling.
triggers:
  - topic:project-standard
  - topic:best-practices
  - topic:new-project
  - topic:audit
  - phrase:"best practices"
  - phrase:"new project"
  - phrase:"audit this app"
  - phrase:"bring it up to standard"
related:
  - features/mac-apps/README.md
  - conventions/cli-tui-standard.md
  - conventions/readme-template.md
  - conventions/ui-brief.md
tier: 2
category: conventions
updated: 2026-12-06
stale_after_days: 120
---

# Project standards: which ones apply, and how to check them

Reader: an agent starting, changing or auditing any of the owner's projects.

The owner's standards live in several documents, one per kind of project. Before this
page, nothing pointed a project at the ones that apply, so the owner had to say "this
needs a README banner" or "you missed an app" by hand. Now every project gets a base
layer plus the layers its files show it to be. One command names them and checks them.

## The floor, not the ceiling

Every row here is a minimum. Meet it, then keep what gives the project its character:
art, animation, playful surfaces (owner, 2026-12-06: "WE DON'T WANNA MAKE APPS BORING,
we're just limiting the floor not the ceiling"). Bringing a project up to standard
never removes or flattens such a surface. Name it in the project's `AGENTS.md`
constraints so the next agent keeps it too.

## The layers

| Layer | A repo is this when | The standard |
|---|---|---|
| base | always | this page, `conventions/readme-template.md` |
| mac-menubar | its Swift code uses `NSStatusBar`, `NSStatusItem` or `MenuBarExtra`, and it is not the shared kit itself (`unless` in the rows file) | `features/mac-apps/README.md` and the floor checklist in `features/mac-apps/verify.md` |
| cli-tui | it lives under `shell/zcmd/tools/`, or parses arguments (argparse, clap, cobra, a `bin` entry) | `conventions/cli-tui-standard.md` and its 74-row checklist |
| android | it has an `AndroidManifest.xml` | `conventions/mobile-ux-pattern-palette.md` and the repo's own UI system doc |
| web | its `package.json` names a web framework | `conventions/ui-brief.md`, `conventions/pages.md` |
| service | it has a Dockerfile, `render.yaml` or `Procfile`, or starts an HTTP server | `features/dev-servers.md` |

A project that matches no type one to one gets the base layer and the nearest types.
Say in the work's report which rows you applied and which you skipped, with the reason
for each skip.

## The base layer

| Row | Why |
|---|---|
| A README.md that opens with a banner or cover image | the owner asks for it on every project; `/readme` makes one |
| The README follows `conventions/readme-template.md` | a reader finds what it is and how to run it in one screen |
| An AGENTS.md with layout, build and test, before-done, release, constraints | the next agent starts from it instead of guessing |
| A CHANGELOG.md, newest first, in plain sentences | releases (`conventions/release-notes.md`) and the owner read it |
| A LICENSE | MIT is the account default |
| The version written in one place (`VERSION`, or the manifest) | two copies drift |
| A docs/ folder for anything longer than the README | |
| Tests that run with one command and fail when what they guard breaks | `rules/testing.md` |
| A .gitignore that keeps build output and secrets out | |
| No `...` or `…` in on-screen text, except a menu item that opens a window | a spinner and a verb say it better |

## The command

```bash
S=~/.claude/scripts/standards/standards.py
python3 $S detect ~/Code/Personal/controlelr     # which layers apply, and why
python3 $S audit  ~/Code/Personal/controlelr     # each row: ok, FAIL, or check by hand
python3 $S all mac-menubar                       # every Mac menu bar app under ~/Code
python3 $S new mac-menubar ~/Code/Personal/new-app   # the base files, never overwriting
python3 $S layers                                # the layers and their docs
```

`audit` exits with the number of failing rows. Rows marked "check" need a person or an
agent to look (a live screen, a timing, a hover) and are never passed by the script.

Audit by type with `all`, never from a remembered list of apps. On 2026-12-06 a
"six apps" audit had missed Xenon Doctor, and `all mac-menubar` then found nine repos.

A session that starts inside a repo under `~/Code` is told its layers and this command
(`scripts/standards/standards-inject.sh`, in the SessionStart lane; mute with
`touch ~/.claude/.no-standards-inject`).

## A new repo, or one that just got its GitHub home

`gcc-topic repo` prints this list. A repo is not done when it is pushed.

1. Decide where it lives first. What is on this Mac is the primary; GitHub is its backup. Code gets a
   repo of its own when more than one project uses it; a rule for agents goes in `~/.claude`
   (`PLACEMENT.md`). `~/.claude` links to a repo only when something in `~/.claude` runs from it, as
   `skills/claude-ipc` does. Otherwise a guide names the path.
2. `standards.py new TYPE DIR` writes the base files, and `/readme` and `/svg` draw the cover. Read the
   picture before it is committed.
3. `standards.py audit REPO` with no failing row, then a fresh clone in a temp folder that builds and
   passes its tests: a file left out of the commit shows only there.
4. `gh repo edit` sets the description and the topics. Public by default; `versable-git` is always private.
5. A row in `LOOKUP.md` or the guide that uses it, so the next agent finds it.

## Adding a row or a layer

Rows live in `conventions/project-standards.rows.json`, next to this page. Each row has
an id, a sentence, and a check: `exists` (any of these paths), `grep` (a regex in files
matching a glob, `absent` to invert, `skip_files` to leave tests out), `cmd` (exit 0
passes) or `manual` (what to look at). Put the reason in the layer's own document, and
keep this page's tables in step with the rows.

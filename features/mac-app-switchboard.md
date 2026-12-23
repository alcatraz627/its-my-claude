---
brief: Switchboard (switchboard-mac), the menu bar app for keep-awake, background jobs, room lights, Claude and Codex quota, and what agents may do. It is the template other Mac apps copy their design kit and packaging from. Where it lives, how to run it, and what to borrow.
triggers:
  - tool:switchboard
  - tool:switchboard-mac
  - phrase:"switchboard"
related:
  - features/mac-apps/README.md
  - features/agent-policy.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 180
---

# Switchboard

Reader: an agent about to work on Switchboard, or starting a new Mac app from it.
Read `features/mac-apps/README.md` first.

**Intent.** Owner, 2026-12-11: "switchboard is how it is because it is meant to
be quickly used keyboard-only if need be and let me peek into the system and
everything around". A compact cockpit: every tab and row reachable by key,
every state glanceable. Keep its density; do not make it roomier.

Switchboard puts the switches the owner would otherwise hunt for in five places
behind one menu bar icon:

- keeping the Mac awake
- failing background jobs
- room lights
- Claude and Codex quota left
- what AI agents may do on the owner's behalf

Tabs sit in five spaces (Claude, Records, Desk, Mac, Around), and any tab can be
hidden in Settings. It has no account and no cloud. Its repo also holds the
session hub (`hub/`, port 5400), and the csync phone app reads it headless
through the csync agent (`--json`, `--act`).

## Four surfaces that wait on the owner, kept apart on purpose

Owner ruling, 2026-12-11: these stay separate because each serves its own use
case, time horizon and context. Do not propose merging them into one inbox.

| Surface | Its job |
|---|---|
| Decision page (dp) | One batch of decisions. The agent picks what to show and asks |
| bfb comments | Iterating on one document. The owner picks where to say what, the inverse of a dp |
| Switchboard | The general policy tool, and the only one wired to Claude's hooks |
| frontdesk | The work queue |

Each can link to another. None absorbs another's job.

| What | Where |
|---|---|
| Repo | `~/Code/Claude/switchboard-mac` (GitHub `alcatraz627/switchboard-mac`) |
| Design system | `docs/design-system.md`; sizes and spacing in `Sources/PolicyPanel.swift`, colours in `Sources/Look.swift`. `docs/dev/design-kit.md` covers the old menu only |
| Packaging | `scripts/build.sh` |
| Policy | The agent-policy menu is enforced by hooks; see `features/agent-policy.md` |

## Run it

```bash
scripts/build.sh --install    # build Switchboard.app, copy to ~/Applications, start at login
scripts/build.sh              # build and launch from build/ without installing
```

## Borrow from it

- **The starting kit for a new Mac app.** Copy the design kit, `build.sh`, the
  `--dump` and `--snapshot` flags, and the test runner shape
  (`features/mac-apps/setup.md`, `features/mac-apps/kit.md`).
- **A hover card that launches.** Resting on the icon opens a card with the most
  used tabs and a badge for each thing that needs the owner. Scrolling over the
  icon pages through limits, approvals, bulbs and pinned notes.
- **Timed switches.** "Keep Awake for 2 hours" survives a restart and never
  undoes a change the owner made by hand in between.
- **A safety rule for every switch.** A click can put a protection back but never
  take one away. The one exception asks first.

## Read first

`docs/architecture.md`, `docs/design-system.md`

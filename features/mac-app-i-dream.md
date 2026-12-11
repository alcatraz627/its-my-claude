---
brief: i-dream, the Rust background system that reads every local signal stream daily and surfaces behaviour rules and clusters, plus its SwiftUI menu bar widget i-dream-bar (tools/widget2). Where it lives, how to run it, and what to borrow.
triggers:
  - tool:i-dream
  - tool:i-dream-bar
  - phrase:"i-dream"
related:
  - features/mac-apps/README.md
  - features/mac-apps/viz.md
tier: 3
category: features
updated: 2026-12-03
stale_after_days: 180
---

# i-dream

Reader: an agent about to work on i-dream or its widget. Read
`features/mac-apps/README.md` first.

**Intent.** Owner, 2026-12-11: "i-dream is meant to let me deep dive into the
librarium of dreams and see how is the self-dream and self-heal working, and
also get those interactive visuals to show clustering and associations (which
are very crude and incomplete and hard-to-peruse today) and the i-dream window
has gotten better since we did the first standard audit but it still very
cluttered instead of rich". Spacious; visuals first, lists second
(`features/mac-apps/viz.md`, `features/mac-apps/design.md` "Rich, not
cluttered").

i-dream runs in the background. Since its 2.0 rebuild, the part you read is the
reader:

- **Daily recon.** Joins every local signal stream without a model. It also runs
  the paid extractors behind the usage gate, so it spends tokens.
- **Weekly run.** Names the strongest clusters on one decision page.
- **Rules.** Behaviour rules reach Claude with the prompt they are about: at most
  two per prompt, once per session.

The `[i-dream:…]` lines in hook output come from it.

| What | Where |
|---|---|
| Repo | `~/Code/Claude/i-dream` (GitHub `alcatraz627/i-dream`, Rust) |
| Menu bar widget | `tools/widget2/` (`i-dream-bar`, SwiftUI); `tools/menubar/` is the retired one |
| Project memory | `~/.claude/projects/-Users-alcatraz627-Code-Claude-i-dream/memory/` |

## Run it

```bash
cargo install --path .
i-dream start -d          # run in the background
i-dream status
i-dream widget build      # compile tools/widget2
```

## Borrow from it

- **Every row opens its source.** Each widget row opens the dashboard at the
  thing it describes.
- **Glance, then act.** The widget answers whether i-dream is alive, what moved
  since you last looked, and what waits on you.
- **Rules arrive just in time.** A rule comes with the prompt it is about, not at
  session start.

## Read first

`docs/32-reader-spec.md`, `docs/36-reading-the-widget.md`,
`docs/29-i-dream-2.0-plan.md`. The README marks which sections describe the
older design.

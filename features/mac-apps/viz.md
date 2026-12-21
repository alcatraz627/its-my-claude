---
brief: Graphs, charts and maps inside a Claude-made Mac app, led by i-dream's cluster and association views. Force layout with cluster hulls, zoom and pan, focus with dimmed context, search in place, why-it-links on selection, Canvas drawing with a node cap, and small charts like sparklines.
triggers:
  - topic:macos-menubar
  - topic:data-viz
  - phrase:"graph view"
  - phrase:"clusters"
  - phrase:"associations"
related:
  - features/mac-apps/README.md
  - features/mac-apps/perf.md
  - features/mac-app-i-dream.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Graphs and charts

Owner, 2026-12-11, on i-dream: "get those interactive visuals to show
clustering and associations (which are very crude and incomplete and
hard-to-peruse today)". The general chart method (form, colour, marks) is the
`dataviz` skill. It is a skill of the Claude Code harness, so it is not a file
under `~/.claude/skills/`: load it with the Skill tool (`dataviz`) before the
first chart. If the session's skill list does not offer it, say so in the
report and use the colour and type rules in `conventions/visual-design.md`.

## Cluster and association graphs

| The graph must | Check |
|---|---|
| Lay out with a force layout, each cluster wrapped in a soft hull in its colour | Screenshot: clusters read as groups at a glance |
| Zoom and pan by trackpad and by keys: ⌘+ ⌘− ⌘0 zoom, ⌥ with an arrow pans (plain arrows select, below; ⌘⌥ arrows are the tab keys and ⌃ arrows belong to macOS Spaces) | Drive it with keys only: pan with ⌥ arrows, then select with plain arrows, on one focused canvas |
| Keep the selection in focus, its neighbours lit, the rest dimmed | Select a node; screenshot |
| Show on selection what links each neighbour and why (the shared signal, the count) | Select a node; read the side panel |
| Highlight search matches in place, not in a separate list | ⌘F a term; matches glow on the graph |
| Step through nodes by keyboard: plain arrows move the selection to the nearest neighbour in that direction, Return opens the source | Keyboard-only walk |
| Label clusters by name, nodes only on zoom or hover | Screenshot at two zoom levels |
| Show an empty or thin state that says what is missing | Run with an empty store |

## Drawing and cost

- Draw with SwiftUI `Canvas` (or one `NSView`), not one SwiftUI view per node.
- Cap the nodes drawn (start at about 500); past the cap, show clusters as
  single nodes and expand one on selection.
- Run the layout off the main thread, settle it, then stop. No simulation
  ticking while the graph is still or the window is closed (`perf.md`).
- Cache the settled positions so a reopen does not re-run the layout.

Check: idle CPU with the graph window open and still meets the open budget.

## Small charts

- Sparklines beside figures, drawn only on new data.
- One chart per question. Title it with the question it answers.
- Colour by role from the tokens (`design.md`), never per-chart literals.
- Hover shows the value and its time; keyboard ← → steps points.
- A legend stays dim and lights its entry while the pointer is on that mark.

## For i-dream specifically

Lead the window with the visuals: the self-dream and self-heal flow, the
cluster map, the association graph. Lists come second, as the drill-in from a
selected node or cluster. Keep the existing flow chart (`flair.md`).

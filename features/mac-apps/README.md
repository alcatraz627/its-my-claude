---
brief: Start here to build or change one of the owner's Claude-made Mac menu bar apps (Switchboard, i-dream, sys-monitor, Audio Doctor, NTFSUtil, Xenon Doctor). Index of short guides, which to read for which task, what each app is for, and the read-receipt rule.
triggers:
  - topic:macos-menubar
  - topic:appkit
  - topic:swift-app
  - topic:mac-apps
  - tool:switchboard
  - tool:claude-instances
  - phrase:"menu bar app"
  - phrase:"menu bar widget"
  - phrase:"mac app"
related:
  - features/mac-apps/app-and-command.md
  - features/mac-apps/verify.md
  - features/mac-apps/backlog.md
  - features/mac-apps/widgets.md
  - conventions/visual-design.md
  - conventions/ui-variant-ideation.md
tier: 2
category: features
updated: 2026-12-25
stale_after_days: 120
---

# Mac apps: the guide set

Reader: an agent building, changing, auditing or reviewing a Mac menu bar app
the owner had Claude make. The goal is an app that is pleasant to look at,
fully usable from the keyboard, has character, and costs almost nothing while
idle, without the owner having to ask for each of those.

## Read receipts (the owner's anti-skip rule)

Owner, 2026-12-11: "Do ensure agents don't skip guides and then later make an
excuse for not opening a link they were told to check for an audit".

Any agent told to read a guide or open a link for a build, audit or review
lists every named file or link in its report, each with one line quoted from
it. A file it did not open is listed as `NOT OPENED: <reason>`, and that makes
the report incomplete. The parent rejects a report that lacks receipts and
sends the seat back. A dispatch prompt for Mac app work names the files below
that apply and repeats this rule.

Check: the report's first section is "Read receipts", one row per named file,
each row a quote or a NOT OPENED line.

## What to read for which task

| Task | Read, in order |
|---|---|
| Any work on an app | this file, then the app's own page (table below) |
| A new app | `setup.md`, `kit.md`, `windows.md`, `design.md`, `keyboard.md`, `flair.md`, `perf.md`, `verify.md` |
| A new screen or a redesign | `design.md`, `flair.md`, `motion.md`, `keyboard.md`, `copy.md`, `verify.md` |
| Graphs, charts, clusters, a 3D view | `viz.md`, `perf.md`, `motion.md` |
| Keys, search, focus | `keyboard.md` |
| Words on screen, tooltips, waits, errors | `copy.md` |
| CPU, wakeups, memory | `perf.md` |
| An audit or review | `verify.md` (the floor checklist), plus every file its rows link |
| A Settings window, or merging one in | `windows.md` "One window, two shapes", `settings.md`, `motion.md` |
| A desktop widget | `widgets.md`, `design.md`, `perf.md` |
| An app over a command, or a command that gets a screen | `app-and-command.md`, before any code |
| A specific AppKit problem | `recipes.md` |
| "Update gcc::mac" | `backlog.md`: drain its open rows from the top |

The files:

| File | Holds |
|---|---|
| `setup.md` | Starting a repo, bundle layout, repo files, releases |
| `kit.md` | ClaudeMacKit, the shared Swift package (first slice built), what it holds now, and what to copy for the modules not built yet |
| `windows.md` | Window kinds, Settings window, app menu, Dock and switcher, one copy, quitting |
| `design.md` | Tokens, density, rich without clutter, translucency, variant rounds |
| `keyboard.md` | The shared key set, lists, tabs, selection, search, palette |
| `motion.md` | Durations, spring, reduced motion, what motion costs |
| `flair.md` | The flair catalog: pick at least three |
| `perf.md` | The idle and open budget, and how to measure it |
| `viz.md` | Graphs, charts, sparklines, cluster maps, a 3D view of a real thing |
| `copy.md` | State lines, tooltips, errors, the loading ladder |
| `verify.md` | Headless against live, the floor checklist, tests, the read-receipt check |
| `settings.md` | What goes in a Settings window: About page, live header, size and appearance, previews |
| `widgets.md` | Desktop widgets: feeding, buttons, cost, signing, drawing, proof, and what each app has |
| `app-and-command.md` | An app and a command that do one job: who owns facts and actions, the JSON between them, one kept result, one lock |
| `recipes.md` | Numbered AppKit recipes: badge, hover card, menu rows, process reading, the lid's angle |
| `backlog.md` | What is still to build in this standard and its kit, and what is done. Add a row whenever one app learns something every app should have |

## The floor, not the ceiling

Owner, 2026-12-06: "WE DON'T WANNA MAKE APPS BORING, we're just limiting the
floor not the ceiling". Meet every row in `verify.md`, then keep what gives the
app its character: Xenon Doctor's 3D controller in the button tester and its
breathing "enjoy the game" row, i-dream's flow chart. Bringing an app up to
standard never removes or flattens a surface like these. List each one in the
app's `AGENTS.md` constraints so the next agent keeps it.

## What each app is for

Intent sets density and what gets the focal spot. The owner's words lead where
he gave them; the other rows are taken from each app's page.

| App | Page | Intent | Density |
|---|---|---|---|
| Switchboard | `features/mac-app-switchboard.md` | Owner: "meant to be quickly used keyboard-only if need be and let me peek into the system and everything around". A cockpit: every tab reachable by key, every state glanceable | compact |
| i-dream | `features/mac-app-i-dream.md` | Owner: "let me deep dive into the librarium of dreams and see how is the self-dream and self-heal working, and also get those interactive visuals to show clustering and associations". The window is "still very cluttered instead of rich": visuals first, lists second | spacious |
| sys-monitor | `features/mac-app-sys-monitor.md` | An all-day glance at the machine that adds nothing to the load it measures | compact |
| Audio Doctor | `features/mac-app-audio-doctor.md` | Keep sound on the ranked devices and say why each choice was made | comfortable |
| NTFSUtil | `features/mac-app-ntfsutil.md` | Mount NTFS drives for writing only when safe, and say plainly when not | comfortable |
| Xenon Doctor | `features/mac-app-xenon-doctor.md` | Get two gamepads playing, with one repair button per broken link | comfortable |
| zdictator | `features/mac-app-dictation.md` | Hold a key, talk, and the words are typed at the cursor. No menu bar icon: a Dock icon the owner asked for, a small panel, a floating history and a main window | compact |
| Convert | `~/Code/Claude/convert/AGENTS.md` | A file in, the kind the owner needs out, in two presses, saying beforehand what is lost. No menu bar icon: a window that is a drop target, and a Finder entry | comfortable |
| Space | `~/Code/Claude/space/AGENTS.md` | Say in ten seconds what fills the disk and what is lost if each thing goes, and give room back safely. No menu bar icon: a window | compact rows |

What to borrow from each:

| App | Borrow it for |
|---|---|
| Switchboard | Design kit, packaging, headless flags, key routing and the palette (`docs/dev/architecture.md`, `docs/design-system.md`) |
| Audio Doctor | The panel hanging from the icon, the hover card, one Theme file |
| NTFSUtil | Translucent panel and window, root work behind one sudoers line, a snapshot per state |
| sys-monitor | Near-zero idle cost, process reading, seven desktop widgets, a 3D Mac with live sensors, what every app costs, the Settings window, one pointer shared by every graph, three real sizes |
| Xenon Doctor | Repair-then-recheck rows, self-update from GitHub releases |
| i-dream | A glance widget whose every row opens its source |
| zdictator | A panel that types into the app in front without taking its place, the cursor in a box there, tooltips there, edits listed with undo |
| Convert | An app over commands that holds no table of its own, every action's command shown, the real app tested out of sight (`tests/live.sh`) |
| Space | A ring of what fills the disk, grouped by what losing it costs; every deletion left to its command |

## Rulings in force

| Date | Ruling | Where it lives |
|---|---|---|
| 2026-12-23 | One window an app: Settings is tabs in it, never a second window | `windows.md` |
| 2026-12-23 | Every app but Switchboard has a desktop widget; Switchboard's are its own session's | `widgets.md` |
| 2026-12-23 | sys-monitor measures what each app costs; the app shows it in its window and its widget's last line | `perf.md` |
| 2026-12-22 | A floating window's resize edge is thick enough to catch and glows a bit, in every app | `windows.md` |
| 2026-12-23 | A panel with a height to choose has the same edge at its foot. What it costs comes first, then the drag, then the glow | `windows.md` |
| 2026-12-22 | Each app's banner is its own; never repeat one across apps | `settings.md` |
| 2026-12-22 | One running backlog, drained on "update gcc::mac" | `backlog.md` |
| 2026-12-22 | Every Settings window has an About page, an animated header card, size and appearance at the sidebar foot, and previews where a control shows something | `settings.md` |
| 2026-12-11 | "Show in Dock and app switcher" defaults OFF | `windows.md` |
| 2026-12-11 | State lines are short, one idea, no codes | `copy.md` |
| 2026-12-11 | One shared key set across apps | `keyboard.md` |
| 2026-12-11 | Each app gets flair of at least three kinds | `flair.md` |
| 2026-12-06 | Floor, not ceiling | above |
| 2026-12-03 | Done means used on the real screen | `verify.md` |
| 2026-12-02 | Translucent by layer, never an opaque web-page look | `design.md` |

The old single-file guide `features/macos-menubar-widget.md` is now a stub that
points here.

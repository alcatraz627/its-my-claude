---
brief: Starting or restructuring a Claude-made Mac menu bar app repo. The order to set things up, the .app bundle layout, state and preference locations, the AGENTS.md, CHANGELOG and README shapes, and the release steps.
triggers:
  - topic:swift-app
  - topic:macos-menubar
  - phrase:"new mac app"
  - phrase:"build.sh"
related:
  - features/mac-apps/README.md
  - features/mac-apps/kit.md
  - features/mac-apps/verify.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Setting up a Mac app repo

## Order for a new app

1. **The kit.** Take ClaudeMacKit's built modules (app menu, Dock presence,
   `VisualEffect`) through the vendored copy `kit.md` describes. For the
   modules `kit.md` marks not built yet, copy the files it lists from
   switchboard-mac and ntfsutil.
2. **Packaging.** Copy `switchboard-mac/scripts/build.sh`. It globs
   `Sources/*.swift` (no hand-kept source list), builds a real `.app`, ad-hoc
   signs it, installs to `~/Applications` and registers a LaunchAgent.
3. **Headless flags** before the UI grows: `--dump`, `--snapshot out.png
   [--light]`, `--self-test` (`verify.md`). Copy `scripts/snapshots.sh`.
4. **Tests.** Copy the shape of `tests/run-tests.sh` (bash, swiftc and
   python3, no framework) and one probe from `tests/fixtures/`.
5. **Repo files** below.

Planned: `new-mac-app.sh` will scaffold all of this on ClaudeMacKit (build
script, icon, headless flags, tests, AGENTS.md, release). It does not exist
yet; check with `fd new-mac-app ~/.claude/scripts` before saying it does.

Check: `scripts/build.sh` runs clean and `<App> --dump` prints rows.

## Ship a bundle, never a bare binary

A bare `swiftc` binary works until the app needs a version, its own
preferences domain, or files beside it.

- **Helpers and assets inside the bundle** (`Contents/Resources/lib`), found
  through `Bundle.main.resourcePath`, with an env override (`<APP>_LIB`) so
  tests run them from the source tree. Never hard-code
  `~/.claude/widgets/<app>/…`.
- **State in `~/Library/Application Support/<App>/`**, with an env override for
  tests. When moving state from an old place, copy on first read, never move,
  so a rollback still finds it.
- **Preferences follow the bundle id.** A bare binary's defaults domain is its
  process name. When an app changes identity, copy the known keys once from
  `UserDefaults(suiteName: "<old-domain>")` behind a `migrated…` flag
  (`PreferenceMigration` in switchboard's `AppSupport.swift`).
- **Optional integrations hide, never break.** Anything outside the repo (a
  `~/.claude` script, pm2, a CLI) goes through one `Integrations` check; a
  missing tool hides its row or tab.
- **Icon.** Ship an `.icns` and name it in `CFBundleIconFile` (ntfsutil
  `app/make-icon.sh`). Check: `rg CFBundleIconFile scripts/build.sh`.
- **Signing decides whether macOS asks again.** With a plain ad-hoc signature each build is a new
  app to macOS, so a reinstall asks for the microphone or system audio once more (Audio Doctor,
  2026-12-22). Sign with the shared certificate, "Alcatraz627 Apps": `build.sh` sources
  `Vendor/ClaudeMacWidget/sign.sh` before it builds the widget and calls `app_sign <app>`. The kit's
  `scripts/signing-cert.sh` makes it, once per Mac, with no password dialog. Moving an app onto it
  costs one last round of questions. Xenon Doctor has a certificate of its own, from before.
  Check: `codesign -d -r- <app>` names `certificate leaf`, not `cdhash`. When an app asks again
  anyway, `log show --predicate 'process == "tccd"'` says "Failed to match existing code requirement".
- Set `.accessory` in `main.swift` before `app.run()` and leave `LSUIElement`
  out of `Info.plist` (`windows.md` explains why).

## Repo files

Check: `ls` shows `README.md`, `CHANGELOG.md`, `LICENSE`, `AGENTS.md`, `docs/`,
`VERSION`.

**AGENTS.md** is the setup guide for the next agent:

```markdown
# <App> agent guide

## Intent
<one paragraph: what the app is for, its density, its focal surface>

## Layout
| Part | Code | Job |

## Build, run, test
<the exact commands: build, install, each test, each headless flag>

## Before calling a change done
<which suites, which snapshots, what to check on the real screen>

## Release
<version file, changelog, tag, gh release>

## Constraints
<what must never break, and why; every flair piece the app keeps>
```

**CHANGELOG.md**, newest first, plain sentences:

```markdown
## 1.3.0 (2026-12-03)

### Added
- The app now has a standard menu bar: Cmd-Q quits, Cmd-W closes the window.

### Fixed
- The self-test no longer fails when run as root.
```

**README.md** sections, in this order: banner or cover, one line on what it
does, badges, a screenshot, what it does, install, everyday use, develop and
test, a docs table, license.

## Releases

Check: `gh release list` shows the new tag.

1. Bump `VERSION`; `build.sh` reads it into `CFBundleShortVersionString`.
2. Add the `CHANGELOG.md` entry.
3. Build, run every suite, install, and look at the real app (`verify.md`).
4. Commit, then push.
5. Tag, write the notes with pictures, publish and look at the page: `conventions/release-notes.md`. The pictures come
   from the app's own flags with made-up readings (`--snapshot`, `--probe-panel`, `--probe-settings`).
6. Attach a zip only when the app is self-contained. Ad-hoc signed downloads
   need the quarantine cleared once (`xattr -dr com.apple.quarantine
   <App>.app`) or a right-click Open. Self-update from releases: xenon-doctor
   `Updater.swift`.

Settings shows the version, the update channel (stable or beta), when it last
checked, and "Check now". Check: read the row.

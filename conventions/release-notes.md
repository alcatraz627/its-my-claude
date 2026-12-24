---
brief: How to write and publish a release on GitHub or npm. The title, the one order of sections, pictures (which, how many, where they are hosted), what npm needs beside it, the commands, and the check after publishing. Read before any gh release create or npm publish, in every repo.
triggers:
  - topic:release
  - topic:release-notes
  - topic:npm-publish
  - tool:gh
  - tool:npm
  - phrase:"gh release create"
  - phrase:"npm publish"
  - phrase:"cut a release"
related:
  - conventions/doc-writing.md
  - conventions/pr-screenshots.md
  - features/mac-apps/setup.md
  - rules/git.md
tier: 2
category: conventions
reader: agent
updated: 2026-12-24
stale_after_days: 180
---

# Releases: GitHub and npm

Reader: an agent about to publish a version. Owner, 2026-12-24: "write a proper release for gh / npm releases
please, with images and a standaard structure; follow it from now on".

The reader of a release decides one thing: take it or not, and what it costs them. A commit list does not answer
that. A repo with a release guide of its own (versable-builder
`docs/app-patterns/07-writing-a-release-changelog.md`) follows that one first, and this one where it is silent.

## The structure

Title: `<Name> <version>: <the one thing it brings>`. Tag: `v1.14.1`; in a repo with several packages,
`<package>-v0.8.11`.

Sections in this order. Leave out one with nothing in it.

| # | Section | Holds |
|---|---|---|
| 1 | Opening, no heading | One or two sentences: what a person can do now |
| 2 | `**Upgrade:**` | `nothing to do`, or the exact step. Always there |
| 3 | The main picture | The new thing, when it can be seen |
| 4 | `## Breaking` | What stops working, and what to write in its place. A table: before, after |
| 5 | `## New` | A bullet a capability, name in bold, what it is for. Its picture under it |
| 6 | `## Changed` | What looks or acts differently for someone who asked for nothing |
| 7 | `## Fixed` | What they saw go wrong, not the cause in the code |
| 8 | `## Known gaps` | What was not tried, and what is narrower than it sounds |
| 9 | `## Install` | The command, or the download and its first-run step; the oldest system it runs on |
| 10 | Last line | `**Full changelog:**` and the compare link from the version before |

- `CHANGELOG.md` is the source. Its entry has 4 to 8 in the same words; the release adds the rest round it.
- Length follows what happened. A one-fix release is the opening, Upgrade, Fixed, Install and the link.
- A name a person would search for goes in backticks. A file is a link at the tag, never at `main`.
- Never: commit subjects, a list of files, test counts, "various improvements", plan or ticket numbers alone.

## Pictures

| The release | Pictures |
|---|---|
| Something on screen is new | 1 main picture, and up to 3 more, one a feature |
| Something on screen looks different | Before and after, side by side in a table |
| A movement is the point | A GIF or MP4 under 5 MB, and a still of it |
| A command line tool | Its real output in a code block; a picture only for a full-screen tool |
| Nothing to see | None. Say nothing about it |

- Made-up or sample readings only. No names of private projects, sessions, customers, paths or accounts. Read each
  picture for these, corners included.
- Crop to the thing. Taken at 2x, 700 to 1,400 px wide. Alt text says what is in it.
- Shown with `<img src="…" alt="…" width="560">`, so that the first section is near the first screen: about 560
  for a tall picture, 800 for a wide one, 420 for a detail. Plain markdown let the first one fill a whole screen.
- From the version being released, and not a picture that shows the app in a bad moment (still loading, its
  start-up cost).
- Named for what it shows and the version: `this-mac-1.14.1.png`

**Where they live.** Never committed for a release.

| Repo | Host | Link |
|---|---|---|
| Public | An asset of the release itself | `https://github.com/OWNER/REPO/releases/download/TAG/FILE.png` |
| Private | `clanky-host FILE` (`features/clanky-host.md`), since a private asset needs a login | what it prints |

## npm, on top of that

- A version can never be published twice, so everything below comes before `npm publish`.
- `npm pack --dry-run`: the file list has the build, the README, `CHANGELOG.md` and the licence, and no source maps,
  tests, `.env` or notes that were not meant for it.
- The README is the package's page, and it changes only with a publish. Its pictures need full `https://` links.
- `package.json` has `repository`, `homepage`, `engines`, `files` and `license`.
- `npm version X.Y.Z` writes the version and the tag. Below 1.0.0 a breaking change moves the middle number.
- A test version goes out with `--tag next`, so that `latest` stays where it is. A bad one is retired with
  `npm deprecate NAME@X.Y.Z "use X.Y.Z+1"`, not unpublished.
- It has a GitHub release too, with the same words. `## Install` is `npm install NAME@X.Y.Z`
- Publishing from GitHub Actions uses npm's trusted publishing, not a token kept in the repo.

## Publish

1. Version file, `CHANGELOG.md`, tests, build, and the real thing used once. Commit and push.
2. Write the notes to a file from the template below. `python3 ~/.claude/scripts/style/prose-lint.py NOTES.md`
3. `git tag v1.14.1 COMMIT`, the commit that was built, then `git push origin v1.14.1`
4. `gh release create v1.14.1 app.zip picture.png --verify-tag --title "TITLE" --notes-file NOTES.md`
   Add `--prerelease` for a test version, and `--latest=false` for a fix to an old one.
5. The check, below.

A mistake in the words: `gh release edit v1.14.1 --notes-file NOTES.md`. A mistake in the build: a new version, never
a changed file under an old one.

## The check

1. `curl -sIL PICTURE_LINK` ends in 200 for each one, with no login.
2. Look at the page as a stranger sees it, for pictures drawn, their size and raw markdown:
   `npx --yes playwright screenshot --channel chrome --full-page --wait-for-timeout 4000 PAGE out.png`, then read it.
   GitHub sends a release's pictures as downloads, so step 1 alone does not prove that they show. After an edit add
   `?fresh=1` to the address, and a new number each time: signed out, the old page stays for some minutes.
3. `gh release view TAG --json isDraft,isPrerelease,assets,url`: not a draft, the download is there.
4. npm: `npm view NAME version` prints it, and an install in an empty folder runs.
5. The app's own update check, if it has one, finds it.

## Template

```markdown
One or two sentences on what a person can do now.

**Upgrade:** nothing to do.

<img src="https://github.com/OWNER/REPO/releases/download/vX.Y.Z/main-X.Y.Z.png" alt="What the picture shows" width="560">

## New

- **Name of it.** What it is for, and where it is.

## Changed

- What looks or acts differently.

## Fixed

- What used to go wrong.

## Known gaps

- What was not tried.

## Install

Download `app-X.Y.Z.zip` below. macOS 13 or later.

**Full changelog:** https://github.com/OWNER/REPO/compare/vX.Y.W...vX.Y.Z
```

Worked example: https://github.com/alcatraz627/sys-monitor/releases/tag/v1.14.1

---
brief: When a pull request needs screenshots, how many, how to crop and lay them out in the description, where to host them, and when to replace them after a later push.
triggers:
  - topic:pr-screenshots
  - tool:gh
  - tool:clanky-host
  - skill:pr-description
  - phrase:"attach screenshots"
related:
  - features/clanky-host.md
  - rules/ui-visual-verification.md
  - rules/pr-nobot-noslack-codex-review.md
tier: 2
category: conventions
updated: 2026-12-04
stale_after_days: 180
---

# Screenshots in a pull request

A reviewer should see what a UI change looks like without checking out the branch. A pull request that changes UI files carries pictures of what changed, or one line saying why it has none.

The hook `scripts/hooks/ui-pr-screenshot-nudge.sh` holds this. It refuses `gh pr create`, and any `gh pr edit` that rewrites the body, when the diff touches UI files and the body has neither an image nor the line below. It only reminds on an edit that leaves the body alone, on a body with more than six images, and on a push to a pull request that already shows screenshots.

## When none is needed

Write this line in the body and the hook passes:

```
Screenshots: none, <the reason in a few words>
```

Good reasons: the change is a refactor with no visible difference; the screen cannot be reached without production data; the image host is down (use `Screenshots: pending, <what it waits on>` and add them when it is back). "No time" is not a reason. A reviewer reads this line, so write it for them.

## How many

| The change | Images |
|---|---|
| One screen, one state | 1 |
| One screen that already existed and now looks different | 2, before and after |
| Several screens or several states | one per screen or state, up to 6 |

Six is the ceiling for the visible part of the description. A change that truly needs more gets the six that matter most, and the rest inside a closed `<details>` block. If you are past six, first ask whether the pull request is too big or the shots are too similar.

Pick states by what the diff touches: the default view, plus any state the change adds or alters (open, error, empty, the second language). Do not shoot every theme and breakpoint out of habit. Shoot dark or a narrow width only when the change affects it.

## What each image shows

Crop to the part that changed: the card, the row, the dialog, the form. A reviewer scanning a full 1440 px page for a 200 px difference will miss it. Keep enough around the change to tell where on the screen it sits, usually the containing panel.

- Capture the element or a clip region, never the whole page by default. In Playwright: `locator.screenshot()` or `page.screenshot({ clip })`.
- A full page is right only when the layout itself is the change (a new page, a moved sidebar).
- Keep an image under about 1200 px wide. Two side by side in a table should each be under about 700 px.
- Use staging or sample data. A hosted link is open to anyone who holds it, so nothing from production and no real customer names.
- Name the file for what it shows: `signin-offline-error.png`, not `shot3.png`.

## Layout in the description

Put them under one `## Screenshots` heading, after the summary and before the details.

One image:

```markdown
## Screenshots

![Sign-in page with the offline error above the form](https://host/signin-offline-error.png)

The error appears above the form and the typed email stays in place.
```

Two to six, one row per screen or state. Use Before and After columns only when the screen existed before; otherwise one image column:

```markdown
## Screenshots

| State | Before | After |
|---|---|---|
| Sign in | ![old sign-in card](https://host/a.png) | ![new sign-in card](https://host/b.png) |
| Sign in, offline | none, the page reloaded blank | ![offline error above the form](https://host/c.png) |
```

Every image has alt text that says what is in it, and every row has a label a reviewer can refer to in a comment.

## Hosting

Run `clanky-host <file>...` and paste the markdown lines it prints (`features/clanky-host.md`). It works for private repos and the link does not expire. It needs gcloud signed in.

Do not commit screenshots to the branch. They stay in the repo's history for good, and some repos forbid it outright (winhere-pim does).

## After a later push

Screenshots go stale when a later commit changes what they show. Before pushing to a pull request that already has images, ask of each one: does this push change what is in the frame? If yes, capture it again and replace the link in the body. If no, leave it. Say in your reply which images you replaced, or that none needed it. Fix rounds that only change behaviour (validation, a handler, a test) usually need nothing.

A screenshot taken before the last UI commit on the branch is not evidence of the final state. Compare the capture time with the last commit that touched the screen before attaching one from an earlier session.

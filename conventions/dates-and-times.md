---
brief: How any app or tool shows and takes dates and times. The owner's rulings, and where the code and full design live in versable-builder to borrow or copy.
triggers:
  - topic:dates-and-times
  - topic:timezones
  - phrase:"date picker"
  - phrase:"relative time"
  - phrase:"timestamp"
related:
  - conventions/ui-brief.md
tier: 2
category: conventions
updated: 2026-12-04
stale_after_days: 180
---

# Dates and times

The full design lives in the UI kit's repo, versable-builder: `docs/plan/91-dates-and-times-design.md`, with its evidence in `docs/plan/91-dates-and-times-evidence/facts.md`. The code lands in `@versable-git/ui` in the order that doc gives. A Versable app uses the kit. Any other project borrows from it: copy the pure functions and their tests, or follow the rules below if the code does not fit.

## The rules (owner, 2026-12-04)

1. A date reads in the locale's medium form: `Dec 4, 2026` in English, `2026年12月4日` in Chinese. Every string goes through the locale, so another language needs no new format code.
2. 12 or 24 hour follows the locale.
3. The week starts on Monday by default, and the app can override it.
4. Relative time ("3 hours ago") gives way to a date after 7 days.
5. A zone name never shows in running text. It shows in the tooltip, and always in a date-and-time field.
6. An ambiguous typed date such as `04/05/2026` is refused with a sentence, never guessed.
7. Typed-date order where the locale has no clear habit: month first for `en-US`, day first for other English locales, year first for Chinese.
8. Segmented fields, where each part spins, are not built. That is a follow-up.

## The idea underneath

A stored time is an instant: a UTC string from the server. It is shown in the reader's zone and locale, and nothing converts it twice. A date with no time (a due date, a birthday) is a calendar date and is never put through a zone. Keep the two apart in types and names.

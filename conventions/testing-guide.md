---
brief: What to test in a project of each size, what runs when, and the one table that says so (tests/suites.json, run by suites.py). Read before building a suite, adding a check, or running a long one.
triggers:
  - topic:test
  - topic:testing
  - phrase:"what should I test"
  - phrase:"full test run"
related:
  - rules/testing.md
  - rules/testing-patterns.md
  - rules/exercise-based-verification.md
  - features/s4s.md
  - features/mac-apps/verify.md
tier: 2
category: conventions
updated: 2026-12-23
stale_after_days: 120
reader: developer
---

# Testing guide (gcc::test)

`rules/testing.md` says how much to test one change. This says what a project's whole suite looks like and which part runs when. Evidence: `~/.claude/assets/reports/20261223-testing-guide/survey.md`, eleven projects read on 23 December 2026.

## What the survey found

| Found | Where | So |
|---|---|---|
| Suites stay green with a promise broken | four projects: 12 of 14 planted breaks missed, 11 of 15, 6 of 8 and 4 of 13 | list the promises, break each one, see red |
| Suite and still pictures green, real use broken | scroll, hover, click, the installed copy, the Mac asleep | one check drives the real thing the way a person does |
| Red only because the Mac was busy | six projects | run it alone before believing it |
| Green because nothing ran | four projects | a run must report a count above zero |
| Unit suites are quick (median under 15 s). Browser, app and live-model checks are the long ones | all | split those, not the unit tests |

## By size

| Project | Has | Leaves out |
|---|---|---|
| **Small:** a script, one command, a page | one test file with the main path, an empty input and a bad input; the tool opened once by the name people type | sets, planted breaks, a table |
| **Medium:** a tool used daily, a kit | the above; every flag's default; `tests/suites.json` with a core and a few checks by file; 5 to 10 breaks | a weekly run |
| **Large:** a product with its own server, app or sync | core, about six sets, long adversarial checks, breaks for each promise | a full run on every change |

Large projects spend their effort on two things:

- **Behaviour that must stay the same.** Each promise made to the owner (a ruling, a release note, "it also works when the Mac is asleep") is one line in the list of breaks. That is what stops a fixed thing from coming back broken.
- **Long, hostile runs.** One scenario carries many steps: change of mind half way, wrong claims, repeats, a lost connection, a second window. One such run finds more than twenty single-step tests.

## What runs when

| Layer | Holds | Runs |
|---|---|---|
| `core` | what would hurt at once: it starts, the main path, refusals, nothing lost | every time, under two minutes |
| a set, about six | one area each: keys, sync, looks, one integration | when its files change, and two sets a week in turn |
| `full` | release-only checks: the slow, the priced, the real device | a release, or when asked |
| `breaks` | promises, each with the line that keeps it | after a refactor, after a suite changes, before a release |

This is the owner's ruling for every project (23 December 2026): the core each time, two sets a week, everything only for a release.

## The table

`tests/suites.json` in the project, one row a check:

```json
{"suites": [
  {"name": "unit", "run": "bun test", "set": "core", "count": "(\\d+) pass", "proves": "each module does what its callers expect"},
  {"name": "keys", "run": "python3 tests/ui-check.py out keys", "set": "keys", "when": ["web/**"], "alone": true, "proves": "every shared key does its job in a real browser"}
 ],
 "breaks": [
  {"name": "a link in a card cannot run a script", "file": "web/markdown.js", "find": "safeUrl(href)", "replace": "href", "suite": "unit", "notices": "a link cannot run a script"}
 ]}
```

- `proves` is one line. If a green run proves less than the name says, rename it.
- `count` catches a run that checked nothing.
- `alone` is for anything timed, or driving a browser or an app.
- `notices` names the one test in the check that must fail. Without it any red counts, also a file that no longer parses.
- `copy_setup` (top level) is a command that makes a fresh copy runnable, such as `ln -s ~/Code/x/node_modules .`

```bash
S=~/.claude/scripts/suites/suites.py
python3 $S changed            # while working: core, and what your files call for
python3 $S breaks             # is each promise watched?
python3 $S week
python3 $S all
```

Anything that may pass two minutes goes to the background and work goes on. A red found later is fixed later. Only a release waits for `all`.

## Reading a result

| Says | Means | Do |
|---|---|---|
| `BUSY` | red beside the others, green alone; the log is the red run's | nothing now; three times in a week, make the check wait for a settled state |
| `RED` | red twice | fix it. More than eight at once is one shared cause, not eight |
| `it checked nothing` | exit 0 and no count | the check is broken |
| `MISSED` | the promise was broken and its check stayed green | the check is the bug |
| `OTHER` | red, but not the test named in `notices`: it could not start, or something else broke | plant the break so that it compiles, or correct the name |
| `seen?` | red with nothing counted, and no `notices` | name the test |
| `HUNG` | the break made the check endless | break the condition's result, not its exit |
| `STALE` | the line that kept the promise moved | point the break at the new line, after seeing that the promise still holds |

## Mac apps (gcc::mac)

| Set | Checks |
|---|---|
| core | it builds, `--self-test`, every page opens with something on it |
| looks | pictures in dark and light, at the smallest and largest text |
| hands | real pointer and keys: hover, scroll, click, shortcuts, right-click. Needs a screen turn: `s4s run --needs screen` |
| installed | the installed copy, not the build folder: version, helper, permissions kept |
| busy | under load and after sleep: CPU while idle, no stall |
| data | settings kept across an update, an empty start, a damaged file |

`hands` is the set that finds what the others miss, and the one every Mac app lacked. A still picture never counts for it.

## Terminal tools (gcc::tui)

| Set | Checks |
|---|---|
| core | `lint.py`, and `smoke.sh -- NAME` by the name typed at a prompt |
| logic | the helper's answers, with no screen |
| sizes | pictures at 80x24 and 150x44, read |
| pipes | no terminal, `--json`, an empty list, Ctrl-C half way |

Small tools stop at core and logic.

## Traps

- A stand-in differs from the real thing. Keep one check on the real one, in `full`.
- Test the command with no flags. Every test of one tool passed `-m`, so its default stayed broken for two days.
- A break that does not compile proves nothing: any check goes red. `notices` catches it.
- A copy of the repo in the temp folder fails tests of anything that treats temp paths as scratch. Run those in the real repo before believing the red.
- `git add tests/suites.json` adds nothing and says nothing when the folder on disk is `Tests/`. Check with `git status`.
- `count` above zero does not mean all of them ran. vitest 1.6 takes one `--exclude` and splits it at commas; a row with it wrong ran 171 of 1,463 tests and stayed green. After writing a row, compare its count with the whole suite's.
- A fixture with fixed dates goes red once a "last 14 days" rule passes it. Write dates as days ago.
- Tests write to a temporary home. One suite loaded a large model because it read the owner's own setting.

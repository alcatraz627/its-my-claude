---
brief: gcc topics turn "gcc cli best practices" into that topic's guides, reusable parts and checks, handed to the agent before it starts, with one note at the end if no check ran. Read to add a topic, see what is covered, or tune a wrong match.
reader: agent
triggers:
  - tool:gcc-topic
  - topic:gcc-topics
  - phrase:"gcc best practices"
  - phrase:"gcc::cli"
related:
  - features/owner-signals.md
  - features/hinter-pipeline.md
  - conventions/project-standards.md
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 90
---

# gcc topics

A message that says "gcc" and names a kind of work brings up that topic's row: what to read, what to reuse, which checks to run. Plain words are the trigger. `gcc::cli` means the same and is optional.

It exists for the checks. Over a month of such asks agents usually found one right guide, then stopped: on 8 terminal-tool asks, 2 opened the help-text guide, 3 ran the lint and 5 ran the smoke test.

## Topics

`gcc-topic` lists them and `gcc-topic cli` prints a row. The table is `scripts/gcc-topic/topics.json`.

| Topic | Other names | The end note can see its check |
|---|---|---|
| `cli` | terminal | lint or smoke test ran |
| `tui` | terminal-ui, fzf | smoke test ran |
| `tools` | ztools, z-tools | no |
| `pr` | pull-request | `gcc-gh preflight` ran |
| `ui` | design, screen | a picture was read |
| `variants` | ideation, options | a picture was read (one is enough; it cannot count variants) |
| `motion` | animation | a recording was made or read |
| `mac` | mac-app, menubar | `standards.py audit` ran |
| `repo` | git-repo, github-repo, new-project | `standards.py audit` ran |
| `page` | html, dashboard, report | `check_page.py` ran |
| `test` | testing, suites | no |
| `writing` | docs, prose | `prose-lint.py` ran |
| `plan` | spec, analysis | no |
| `models` | model | no |
| `lm` | local-models, dictation, speech | no |
| `s4s` | screen-slots | no |

## How it works

```
owner prompt ─► hint-injector.sh ─► hinters/42-gcc-topic.sh ─► topics.py match
                                                                  │
      the row, once per topic per session ◄───────────────────────┤
                                                                  ▼
                                           .turn-state/gcc-topic-<session>.json
                                                                  │
agent stops ─► stop-arbiter.py ─► hooks/gcc-topic-stop.py ◄───────┘
                                    files changed, no check since the row?
                                    └─► one note; the agent reads it and goes on
```

| Rule | Detail |
|---|---|
| Fires on | "gcc" as its own word, near a guide word (guidance, best practices, rules) or an asking word (check, consult, look up), with a topic in the same clause or the one before. A topic in the next sentence stays silent: over a month of real messages that rule caught nothing right and one thing wrong |
| Never fires on | `gcc-gh`, `gcc-work`, `gcc-mods`, `/gcc-proposal`; pasted blocks; messages over 3,500 characters unless they spell `gcc::cli`; talk of compiling; "don't use"; a request to save something, unless it spells `gcc::cli` |
| Size | five lines at most, three topics at most; two or more topics get one line each |
| End note | once per topic per session, as Stop `additionalContext`: never a block, never a question for the owner. Only a check run after the first change counts, and only when it ran: its name in a brief, a task or an `echo` does not |
| Counts as a change | an edit tool, or a shell redirect, `tee`, `sed -i`, `cp` or `mv`, on a file the topic's `files` pattern matches, outside temp folders |
| Blind to | edits and checks made by a sub-agent, and files changed by a script the agent ran |
| Can misfire | when the topic's work is queued for later and the agent changes other code first. That spends the topic's one note |
| Mute | `touch ~/.claude/.no-gcc-topic` (hint and note) |

A sub-agent never sees the hint. `seat compose` covers it: a brief that names `gcc::cli` gets that topic's guides in its reading list.

"Save this in the gcc" is the `save-in-gcc` row of `features/owner-signals.md`. The matcher reads that row's patterns so a save is not taken for a question.

## Adding or fixing a topic

1. Add an entry to `topics.json`:

   | Field | Required | Meaning |
   |---|---|---|
   | `id`, `also` | `id` | the name, and other names it answers to |
   | `hears` | yes | regexes on the lower-cased clause; any one names the topic |
   | `read`, `reuse` | yes | entries with a `path` from `~/.claude`, a `say` to print instead, or both |
   | `extra` | no | one more line with its own `label`, for a guide that applies sometimes |
   | `check` | yes | `say` is the command to run; `ran` is a regex on "Tool argument" that proves it ran. Without `ran` the end note stays silent |
   | `files` | no | which changed files make the check worth asking for; default is anything but docs, data and pictures |

2. Run `gcc-topic lint`. It fails on a path that moved, a bad pattern, a reused name or a row over five lines.
3. Run `gcc-topic check "the message"` on the wording that should fire and on two ordinary ones that should not, and add them to `scripts/gcc-topic/topics.test.py`.

## Is it working

`logs/gcc-topic.jsonl` has a row per `hint`, `ran`, `note` and `skipped`, with the words that fired it. Review on 5 January 2027. Keep it if most hints with file changes end in `ran` and wrong matches stay under 1 in 5; otherwise remove it.

| Matcher, replayed | Topic asks caught | Saves caught | Topic hints that were wrong |
|---|---|---|---|
| The month it was tuned on (22 Nov to 21 Dec) | 24 of 29 | 17 of 17 | 4 of 28 |
| 95 held-back messages (20 Sep to 20 Nov), first run | 6 of 10 | 21 of 29 | 3 of 9 |
| The same 95 after adding "scour" and "look up" | 8 of 10 | 21 of 29 | 3 of 11 |

Another 12 held-back messages asked about work with no topic here (writing style, RCAs, infrastructure, sub-agents). It stayed silent on all 12. Writing came up most, so it has a row now; that row is not in the numbers above.

| Part | Path |
|---|---|
| Table, engine, tests | `scripts/gcc-topic/topics.json`, `topics.py`, `topics.test.py` |
| Hinter | `hinters/42-gcc-topic.sh` |
| End note and its tests | `scripts/hooks/gcc-topic-stop.py`, `gcc-topic-stop.test.py` |

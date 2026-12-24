---
name: refactor
description: Audits an app that has grown messy (code, behaviour, interfaces, modules, architecture), then cleans it up in small proved slices with nothing lost. When someone calls an app or repo messy, tangled, inconsistent or hard to change, offer it by name and start on a yes. Not for one diff (/simplify).
allowed-tools: Read, Grep, Glob, Bash, Edit, Write, Agent, Skill, TaskCreate, TaskUpdate
user-invocable: true
argument-hint: "[area or complaint] [--audit] [--next]"
---

## Brief

A refactor run for a whole app or one area of it: find what makes it hard to change, prove what must survive, then fix it one slice at a time, each slice proved before the next starts. It ends with fewer places to look and nothing missing. "Leave it alone" is a valid result.

## Step 0

Read `~/.claude/skills/refactor/GUIDE.md`. It holds the judgment this procedure uses: the layers, trial cuts, what proves a move, and the traps. The plan quotes the guide's rule beside each cut it refuses.

Read `~/.claude/skills/GUIDELINES.md` (locks, notes, summary box). Then the past runs: `rg -n -A 12 "^## refactor:" ~/.claude/skills/runtime-notes.md`, and the same file inside the repo when it has one. Then the repo's `CLAUDE.md`, its rules, and any earlier audit. Plans sit in a hidden, ignored folder that a plain search skips, so name it: `rg -il --hidden --no-ignore -g "*.md" "trial cut|refactor plan|code audit" <main checkout>/.claude/output <main checkout>/docs`. A cut an earlier audit refused stays refused unless its reason is gone. When that audit is under about a month old, carry its problems and refusals over, survey only what changed since, and spend the time on steps 4 and 5 of the audit.

**Intake:** run `~/.claude/skills/shared/intake.md` with guide `change`, or carry the `INTAKE` block you were handed.

## Usage

```
/refactor                    the whole repo: audit, then slices
/refactor <area|complaint>   one folder, screen or complaint ("replies feel random")
/refactor --audit            stop after the plan
/refactor --next             the next open slice of the plan already on disk
```

**Offering it.** When the owner calls an app messy, inconsistent or hard to change, say in one line what a run would look at first, and offer it. When they asked for a specific fix, do the fix and offer after. Start only on a yes or on the command itself. That yes covers the audit and every slice that changes no behaviour. Commits, pushes and releases still follow `~/.claude/rules/git.md` and the repo's own rules.

**Which instrument.** One recent diff is `/simplify`. One known structural change with its approach settled is `/build-change`. A page's look is `/ui`. This skill decides what to change across an app.

**`--next`.** Open every plan under the main checkout (`<first line of git worktree list>/.claude/output/*-refactor*/plan.md`), since an older one can hold open work too. Answer "Can it run now" again. Then, in this order: close each "check later" row whose date has passed, finish a slice marked `doing` (read its commits first), take the first slice marked `open`.

## Can it run now

Run `python3 ~/.claude/skills/refactor/survey.py <repo or folder>` first. Its opening lines say which branch it read, how far this folder is behind, and which branches and worktrees have work in them. A folder is often parked on an old branch: audit and build on the branch the survey read, from a worktree on it.

| Question | How to see it |
|---|---|
| Who else is changing this area? | The survey's "At work here", then `git log --oneline --stat <branch> --not <main>` for each branch it names, `gh pr list`, and sessions in this repo (`claude-ipc peers`, status `live` or `idle`). Peers show a folder only, so ask those what they have open. |
| What is this checkout, and what does a push do? | The repo's `CLAUDE.md` and release script. If it is what the owner runs, or a push releases, build each slice in a separate worktree and bring it over only when its checks pass. |
| How will a change be seen working? | Name the way for this kind of product: browser, installed app, emulator or test phone, command line, a recorded request, a caller in another repo. |
| What checks exist, and are they green? | Run them once and keep the result. A red one is fixed or set aside by name first. |

**When the usual shape is missing:**

| Missing | Do |
|---|---|
| Someone else is rebuilding the area | Run only the reading steps of the audit (1, 2, 3, 4, 6), with no builds and no planted breaks. Send that session the promise list and the problems by `claude-ipc`, propose slices for after they land, and stop. Work on a part they have not touched only when they agree and it is in other files. |
| There are no checks | Skip the planted breaks. The first slice is the checks for the promises, in whatever the repo already has for tests, or a small script. |
| The checks never finish clean on a busy machine | Run them in a copy, one suite at a time, and rerun a red one alone. A check that waits a fixed time is made to wait for the thing itself, and that is the first slice. |
| The area is one huge file | Score the newcomer test on the class or function, not the file. Map it first by listing its types, functions and shared fields. The first slice moves whole pieces out, unchanged. |
| A release needs the owner, a store or a device | Prove each slice on the test build, batch the release, and say so in the plan. The next slice starts after the proof. |

## The audit

Write `<main checkout>/.claude/output/<YYYYMMDD>-refactor-<area>/plan.md` as you go (for `~/.claude`, `~/.claude/assets/reports/<YYYYMMDD>-refactor-<area>/plan.md`). Its first line says which commit was read. Its readers are the owner, who reads the top, and the next agent, who works from the tables. Start it with `<!-- sessions: <id>@<date> -->`.

An app takes about an hour and one area about twenty minutes. When time runs out, keep the promise list and the problems, and cut the number of areas.

1. **The leads.** The rest of the survey (`--skip GLOB` for built files, `--tests GLOB` for tests it does not spot, `--at REF` for another branch) lists files that are big and always changing, files that change together, blocks that exist twice, and constants set in several files. That last table finds one fact kept by several middling files, which the size list never shows. Read each file before calling it a problem. For the top five, say what the file is for in one line; an "and" in that line is a lead. A long file nobody struggles with is not one.
2. **The complaints.** Write 8 to 12 plain requests this area gets, from the owner's words, the feedback file, issue titles and past fixes, with at least one for each of the busiest files the survey found. Write the right answer for each before anyone else sees them. Then the newcomer test: copy only the docs and the output of `git ls-files` to a scratch folder, and send one Sonnet seat (through `/subagent`) to that folder with the requests, told to open nothing else. The harness also hands a seat the `CLAUDE.md` and recent commit titles of the folder this session is in, so have it say first what it was given. Score the first answer it gives to each, right and sure, and read its list of what misled it. Have it also write four new requests of its own to a separate file, which nobody opens until Closing.
3. **The layers.** Answer the guide's question for each layer, with its measure. They are a starting set: speed, build, data and docs count too when a complaint points there. Look at every surface a person or a caller meets, in the sizes and settings the owner uses, for the same thing done or worded two ways. Then search the docs and comments for "the one place", "always", "never" and "only", and test each such sentence against the code. A false one is a finding.
4. **The promises.** One row each: the promise, where it was made (release note, help, README, owner ruling, test), the state it holds in, and the check that would notice its loss. Read the README and help text for the area line by line, then release notes, project memory, comments in the code, and what the docs say about anything the last few commits changed: every "saves by itself", every key and every warning is a row. A list that holds only what already has a test is not finished. In a repo with a `tests/suites.json`, each promise a test can hold is also a row of its `breaks` (`~/.claude/conventions/testing-guide.md`), so it outlives this run. A promise about looks is checked by a picture before and after. One that needs the whole app running, such as a click on a menu bar icon, is marked `by hand`, with who tries it and when. A dated list from an earlier run counts when its checks still pass.
5. **The planted breaks.** In a copy that can build and run its tests, break the promises that matter most, one at a time: every one that would lose a person's work, spend money or do a thing twice, then others up to about 15. Run the script on unbroken code first and read how many tests ran and which already fail there: a break is caught only by a test the unbroken run passed. Keep the copy out of the temporary folder, where some tests fail on their own. Then include one break you know is caught. A runner that crashes looks like "all noticed", and one that ran a single file looks like "all missed". Run them in the background, in copies, while you read on. Put a file back only after its run has ended, since some checks read the source as they go, and put back what the check built too: a build made with a break in it turns the next check red or green for the wrong reason. Record beside each break whether it built and which suite noticed. One that passes is shown to change something before its check is called blind: the code may protect twice. Where showing that is costly, as in a background service, leave it to the slice that adds the check, which must go red on it. A break the fast suite misses needs a fast check before the slice that goes near it, even when a slow one would catch it.
6. **The problems.** One row each: what is wrong, the evidence (`file:line` or a count), what it costs today, and what would prove the row wrong. Measure a row about looks or speed before writing it. Drop a row with no cost.
7. **The trial cuts.** Try the cut for each structural problem you intend to fix, and record what crosses it and how many tests patch what would move. Where a build is slow, list the free names with a script instead. Keep the refusals.

## The plan

Order slices by cost removed against risk, cheap and certain first. Keep them in one table with a state (`open`, `doing`, `done <commit>`, `refused <why>`) and:

- the commit it starts from, the problem it ends, and the number that will show it (callers left, names crossing, places that decide)
- the files it may touch
- the promises it goes near, and the check for each
- how it is undone

A step put off is a row too, with who does it and by when. Without a name it is done now. A slice handed to another agent takes its put-off rows with it in the brief. The report to the owner is the last row, written when the plan is, so a run whose slices all shipped still shows as open.

Merge slices that only make sense together. Cut any slice whose only gain is a shorter file. If nothing is left, report `leave it alone` with the reasons and stop.

Set aside for the owner, with a drafted answer each: removing or merging anything a person uses, changing behaviour, retiring an old version that still runs, and anything that costs money. More than three go on one decision page. The other slices start meanwhile.

With `--audit`, stop here. Otherwise put each slice in the Task list and go on.

## A slice

Nothing moves before the promise list is written, even when the cut looks clean.

1. **Checks first.** Add the missing ones for the promises it goes near. See each go red on a break and green again. A check that lists files by folder or name must still see the code after it moves: make it fail when it finds fewer files than it should. When no test can load the code until it has moved, the replay below proves the move and the checks come straight after it.
2. **Before: the replay.** Run every command, stored record or recorded request the slice goes near through the old code and keep the output. Do it once under each place a setting can come from (none, the owner's own, a file, the environment), and on the owner's real data, read only and kept on this machine. Run the old code from an untouched copy in a folder beside the new one, and compare old with old first, so a path or a clock is not read as a change. Then the pictures, the count, and a speed reading if timing matters. A live app's pictures move by themselves: when old and new differ, picture both at the same moment, three times.
3. **Move.** Move the code unchanged, its tests with it, and every caller. Delete the old name. Run the checks. Then `python3 ~/.claude/skills/refactor/moved.py --from <commit before> OLD... --to NEW...` prints only the lines lost, added or out of order; account for each in the slice's row, and give a rename the move needed as `--swap`. Commit that alone: docs and other fixes go in their own commits.
4. **Simplify** what the move exposed. Run the checks. Commit.
5. **After.** Run the same replay on the new code and explain every difference. Compare with the "before" in every promised state the slice goes near. Then use the product as the owner does, by mouse and keys, since pictures hide lost focus and dead keys. Try each `by hand` promise here. On the owner's desktop, check which app is in front before every key and stop when it is not yours. Put the paths of the pictures or output in the slice's row.
6. **Second reader**, when the slice changes when work happens (lazy, cached, shared, in the background) or rewrites more than about 500 lines beyond a pure move: `python3 ~/.claude/scripts/review-lane/review-lane.py review --lane codex --repo <dir> --range <before>...HEAD --focus "<what the old code guaranteed; which guarantee is gone?>"`. Ask it too how each new check could pass while the thing is broken. Check every finding against its line.
7. **Ship** it the way the repo ships, with the approval the repo needs, and see it working there.
8. **Record** the number before and after, and what was learned.

Do not edit sources while a suite, a build or an install is reading them: many runs build at the start, so they test whatever is half written. Work in one copy and run in another.

Stop and rethink when a slice needs a behaviour change to work, when the trial cut was wrong, or when a second slice in a row turns up a lost promise. That last one means the promise list is short, so go back to it.

One builder works in one area at a time. When slices share no files, each agent gets its own list of files through `/subagent`.

## Closing

1. Run the newcomer test again with a new seat: the same requests, answers rewritten for where things now are, and the four that were kept closed. Report those four apart, because whoever fixed the docs had seen the others.
2. Walk the whole promise list once more on what shipped.
3. Fence only what has grown back before, as a count that may only fall.
4. Update the repo's map or `CLAUDE.md` where a file moved, where the newcomer was misled, and beside any part with a cut worth taking on the next visit. Do not add a document about the refactor.
5. Add "check later" rows to the plan for a day or two on: what the owner uses, what the logs show.
6. Report to the owner in this order: what is easier now, what they may notice, what waits on them, what was measured and left. Then the numbers: newcomer score, callers, places that decide. Take every number from the output as you write the report, not from memory. Leave line counts for last, or out. End with the summary box from GUIDELINES §2, its `skipped` part filled in honestly.

## Boundaries

- No behaviour change inside a move. A bug found on the way is its own commit after.
- Nothing a person uses is removed without their word and a list of where each part went.
- No new framework, layer, limit or option without a defect or a missing check named beside it.
- No big-bang branch. If the slices cannot land one by one, the plan is wrong.
- Another session's files, worktrees and changes are left alone, and so is a file they are editing.
- Vendored, generated and pinned files are changed at their source.

## Validation

This skill is judged on whether the next change got cheaper with nothing lost.

| Check | Pass |
|---|---|
| Newcomer score, same requests before and after | A higher share right. At 90% or more before, say the test had no room to move and use the slice numbers. |
| Every promise a slice went near | Names its check and the break that turned it red, or the before and after pictures. The break run has its green control beside it |
| Each slice's own number | Moved the way the plan said, or the slice is reported as a miss |
| Callers of each new shared part | None still doing the job by hand, or the ones left are listed |
| "Check later" rows | Closed at the next `--next`. A lost promise found there gets an `/atone` entry and a new promise row |

## Runtime notes and ledger

Print two to six lessons, then prepend them as `## refactor: <repo, area> · <YYYY-MM-DD HH:MM>` with `bash ~/.claude/skills/shared/prepend-runtime-note.sh --global refactor <entry.md>`: which part of this procedure was missing, misleading or skipped, and what you did instead. In a public or customer repo, leave names and data out. Then:

`bash ~/.claude/scripts/skill-log.sh record refactor --task "<repo: area>" --outcome unknown --corrections 0 --note "slices=<done/planned> newcomer=<before→after> lost=<n>"`

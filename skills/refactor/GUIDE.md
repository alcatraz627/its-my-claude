---
reader: agent
brief: What makes an app messy, how to tell a real seam from a tempting one, how to prove nothing was lost, and what not to do. The knowledge behind /refactor, from eight repos.
---

# Refactoring guide

A refactor changes how a system is put together and leaves what it does alone. It is worth doing when the next change becomes cheaper: fewer files to open, fewer places to keep in step, fewer ways to be wrong. A shorter file is a side effect.

The cases come from eight repos: a browser extension, a Slack bot, three Mac menu bar apps, a phone app, a web kit, and the agent tooling itself.

## Five layers to look at

Ask each question of the target. The measure is what makes an answer more than an opinion.

| Layer | Question | Measure |
|---|---|---|
| Code | Which function can everything reach into? | Shared mutable variables, not lines. One panel held 30 of them across 75 inner functions, so every edit had to be checked against all 75. |
| Behaviour | Where does the app answer the same question two ways? | List every place that decides it (a state word, a size, who gets a message) and compare the answers. Three lists of the same nine states disagreed on four. |
| Interfaces | What is passed along that nobody declared? And who can write to it without naming it? | Keys on a shared record, options with one caller, settings no code reads. For the second: ambient state such as context variables, thread-locals and globals a wrapper sets. One record had all 96 keys documented and still took writes from runs it did not belong to. |
| Modules | Which files cannot change alone? | `survey.py`: pairs that change together, blocks that exist twice, constants set in several files. |
| Architecture | Can a newcomer find the right file? | The newcomer test, below. Also: two owners of one fact, and a fact stored in one shape and shown in another. |

For an app that runs all day, ask one more about behaviour: what does it do in each state nobody is watching, such as hidden, asleep, or opened and closed at once? One app's two faults of the week were both there.

These are a starting set. Speed, the build, stored data, the test suite and the docs are looked at the same way when a complaint points there.

A person's complaint is usually about behaviour or architecture, even when it is phrased as "the code is a mess" or "this app feels messy". On screen, look for the same row, wait, empty state or key drawn by different code on each page.

## The newcomer test

Write 8 to 12 plain requests in the words a user would use ("the reply is sent twice", "make the small text bigger"). Write the right answers first. Give a fresh seat the docs and the file list only. Record two numbers: right, and sure. When right is near the top, the gap between them is what is left to improve. The list of what misled the newcomer is often worth more than the score. Where everything lives in one file, score the class or function.

One repo went from 3 of 12 to 11 of 12 and called this its best measure, with line counts the worst. Two later repos scored 9 of 10 and 12 of 12 before any work, and there the list of what misled was the useful part. Run the same requests before and after, with a few the person fixing the docs has not seen.

## Finding a seam

A seam is a place where the code can be cut with little crossing it. Cut where two different reasons to change meet. Length alone is never the reason.

**Trial cut.** Move the block to a scratch file and let the compiler, type checker or a free-name script list every name it needs, then every name the rest needs back.

| What crosses | Call |
|---|---|
| Nothing, or plain values | Cut. It was a pure function in hiding. |
| A handful of values, few of them changing | Cut. Pass one small typed object, return a few functions. |
| Few names, but many tests patch what moves | Count those patches first. Two cuts looked alike by names, 3 and 8; one had 4 patches to move and the other 46. |
| Many names, several of them changing | Leave it. The cut would move the tangle into a parameter list. The real work is to give that state a type and one owner, which is planned on its own. |

Write down the cuts you measured and refused, with the names that crossed. A cut worth taking on the next visit goes where that visitor will look: one line beside the part in the repo's map ("cut this when you change it"). A plan file is read once.

**Where to stop.** The longest file is often the least worth splitting. Leave a parser, a renderer that walks a document in order, a dispatch table, and a long flat file of short functions. Leave two things that look alike and mean different things: a merge that needs an option only one caller uses is not a merge. A better structure that pays only on some future change is written down and tied to that change, then done with it.

## Knowing nothing was lost

**Tests are not the promise.** Promises live in release notes, help text, the README, owner rulings, and earlier replies as well as in tests. Write them as a list before touching code, and include the state each one holds in: the other machine off, no network, an empty list, a very long name, the phone, the owner's own saved settings. One rewrite made a live connection compulsory and broke offline sending. Every check had run with the connection up, and the promise was in an old release note.

**A green suite may be blind.** Before the first move, break the code on purpose in several places that matter and see which suite goes red. Unnoticed in six repos: 3 of 12, 2 of 14, 4 of 13, 4 of 8, 11 of 15 and 12 of 14. One of them let a link run a script, and the 11 were found under 994 green tests. Name the suite that noticed. In a note editor the fast tests missed all of the first 7 breaks, and after checks were added for those, all of the next 15: no save on a pause, no save on leaving, typed words overwritten by the disk. A slow browser run held some of them. The second list came from reading the README, which the first had skipped. For each break the fast suite misses, add a fast check first. Then confirm the check stays green on good code, since a check that fails on anything also "catches" every break. The same goes for the script that plants them: twice in one night a wrong flag made it report every break as caught, then every break as missed.

**What the old way gave for free.** Before making work lazy, cached, staggered or shared, list what doing it all, every time, guaranteed: order, freshness, one shared read, a value that can still change, a test's override. A panel made faster this way passed 101 tests and had six faults.

**Each proof has a blind side.** Pictures hide lost focus, dead keys and a first letter dropped from a search: one split called done from matching pictures had eight such faults, most of them older than the split. Tests hide what a person sees. A build hides everything. Use two kinds.

**Strongest proof first:**

1. Recorded real inputs replayed before and after, compared byte for byte. One slice passed its own checks and broke the help of every tool; replaying 68 outputs under four settings showed it in a minute, and one of those settings alone would have hidden half of the faults.
2. A walk of the running product through each promised state, with the pictures looked at.
3. Unit and type checks, and the production build on production's own version.
4. A second reader from another model family, told what the old code guaranteed and asked which guarantee is gone. In one repo this confirmed 21 of 21 findings.

**Speed is read on both versions at once.** On a busy machine the same build gave 9.4% and 14.3% of a processor on one day. Run old and new side by side, or count work done instead of time.

**Measure the result, not the setting.** A text size control saved its value and changed nothing, from its first day, because the check read the setting. Read the drawn size at two values and require a difference.

## Making the change

- **Move, prove, then simplify.** Three commits. A move with no edits can be reviewed; a move with improvements cannot.
- **A bug found while moving is its own commit, after.** The move keeps the bug.
- **Delete the old name in the same commit.** An alias hides the callers you missed. Without it the compiler finds them.
- **Tests move with the code.** A test that patches the old location patches nothing and still passes. The same goes for a value turned into a constant that a test used to override.
- **Moving the callers is the refactor.** A new shared part with the old copies still in use is one more copy. Count callers doing the job themselves before and after. One app added a full parts layer and the hand-made count went from 221 to 218.
- **One slice at a time, released and seen working before the next.**
- **A check that finds code by folder or name can go quiet.** Two safety checks listed one folder; the code moved to a subfolder and both stayed green on nothing. Make such a check search everywhere and fail when it finds too few files.
- **A look change is its own step.** Seven buttons made into one moves pixels, so it cannot ride along with a move.
- **In a framework where structure drives redraws, a new component is a behaviour change.** Move the code as it is first, and make new types later with a speed reading.
- **Before adding a name to a shared kit, search every app that compiles it in.** The same name may already mean something else there. Search the file itself too: a second function of the same name in a 1,200-line script broke every command.
- **Follow a split the repo already has.** Copy the shape of its best existing module. No new framework, base class or event bus.
- **What is stored and what is shown change in separate commits.**
- **Do not edit what a running suite, build or install is reading.** One install failed halfway this way, and one browser run built from half-broken source and reported that all was well.
- **No note in the code about the refactor.** History belongs in the commit.
- **Parallel agents take whole pages or modules** with named files. Three agents given one written standard made three different heights for the same row; they needed one shared class.

## Before calling something unused

A missing import proves little. Look for callers in: hooks, settings, schedules, shell aliases, docs that tell people or agents to run it, other languages in the repo, stored data, other repos that pin a version, and the owner's own habits. The last change may have cut the link by accident.

A page, button, shortcut or setting a person has used is removed only on their word. Hand them a list of every item with where its job went: kept, moved, merged, dropped. Move the files to the Trash with an undo list.

## Traps that belong to a place

Read the repo's own instructions for these before the first edit, because each one makes a normal habit harmful:

- The folder is parked on an old branch. Three of eight repos were 13, 95 and 985 commits behind their main branch.
- The checkout is the running service, or every session on the machine reads it live.
- Pushing publishes, releases or deploys. A "release script" is not a way to test.
- Other sessions have worktrees and unsaved files here. A clean-looking worktree can be someone's.
- A folder is a pinned copy from another repo. Fix the source, then sync.
- Files are generated, pinned by hash, or listed by name in a build or test file, so moving a type breaks something far away.
- Prompt text is code. Moving a sentence changes behaviour that only a model run shows.
- The repo is public: no names, quotes or customer data in commits or fixtures.
- Production runs an older language version than this machine.

## Keeping it clean

Add a fence only for something that has already grown back or clearly will: a count, held in a file, that may only fall. Good ones count callers that bypass a shared part, long shared scopes, colours typed by hand, or places that decide the same thing. Let a real exception step out with a written reason and its own cap.

A guide alone is weak: one repo had four design guides and still shipped a form with the system's own buttons, until a check failed on them. A general limit nobody tied to a defect gets muted, or bends good code around it.

## What goes wrong most

| Shape | Tell |
|---|---|
| Called done from tests | Nobody used it in the owner's own settings and screen size |
| The structure was the complaint, and it was polished | The new version has the same sections |
| Only the named instance was fixed | The sibling pages were not searched |
| The shared part grew and the pages did not shrink | No caller count in the report |
| A cause was guessed and shipped as a fix | No measurement before and after |
| A red check was called machine load, or a fault, without looking | Rerun it alone, then read what the screen or log said at that moment. Three of one night's failures were checks reading a moment too early |
| Limits, types and layers were added because they are good practice | No defect is named beside each |
| An odd line was simplified | It answered a recorded bug: read its history first |
| The clean-up added more than it removed | New files with one caller |

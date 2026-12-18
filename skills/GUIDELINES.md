# Shared Skill Guidelines

> **Mandatory for all skills.** Every skill must read this file as its **first step** and apply all rules for the entire run. These rules override any conflicting instructions in individual SKILL.md files.
>
> **Fallback (which GUIDELINES.md to read).** This GLOBAL file, `~/.claude/skills/GUIDELINES.md`, is the canonical default. When a skill's Step 0 says to read `.claude/skills/GUIDELINES.md` and the project has no local copy (most projects don't, and that is expected, not an error) read THIS global file instead. Never skip the rules because a project-local copy is absent, and never scaffold one just to satisfy the step.
>
> **Need a reference file?** See `~/.claude/LOOKUP.md`: the address book for all config, shared references, hooks, and scripts.

---

## 1. Forbidden Paths

Never read from, write to, modify, or delete files in these locations:

| Path Pattern                        | Reason                                                     |
| ----------------------------------- | ---------------------------------------------------------- |
| `node_modules/`                     | Third-party code: enormous and irrelevant                 |
| `.git/`                             | Version control internals                                  |
| `dist/`, `.next/`, `build/`, `out/` | Generated build artifacts                                  |
| `.env`, `.env.local`, `.env.*`      | Secrets and environment config                             |
| `*.pem`, `*.key`, `*.cert`          | Cryptographic material                                     |
| `coverage/`, `.turbo/`, `.cache/`   | Tool caches                                                |
**Rules:**

- Never pass `node_modules/` to any Glob, Grep, or Read: always exclude it
- **Never Glob or Grep from the home directory (`~/`)**: this causes timeouts on large filesystems. Always resolve to a specific project root first, then search within it.
- Never **write** outside the project root (directory containing `package.json` or equivalent project marker) unless the task explicitly requires it
- If a resolved path matches any row above, skip it silently and note it in your summary

---

## 2. Rules

### Safety

- **Commits and pushes follow the repo's protection status** (user ruling 2026-07-11). Protected repos: an entry in `~/.claude/protected-repos.list` or a tracked `.claude/require-user-commit` marker, enforced by guard-user-commit.sh: are USER-commit-only: prepare the change, present the diff, hand the commit to the user. Unprotected repos: the agent may commit per logical unit and push as part of in-scope work. Pushes touching `main`/`master` anywhere still require the push-gate's fresh per-push approval (guard-git-push.sh: print the owner the line `approve push <nonce>` once and keep working; his typed reply from any client writes the sentinel, and never AskUserQuestion for it)
- **Always confirm** before overwriting a file that already exists and was not created by this skill run
- **Never delete** files; if cleanup is needed, report what would be deleted and ask the user
- **No force operations**: do not use `--force`, `--no-verify`, or `rm -rf`
- **Safe delete**: never use `rm` to delete files. Use `trash <path>` (macOS built-in) which moves to Finder Trash. A PreToolUse hook blocks `rm` automatically. Full reference: `shared/safe-delete.md`
- **Asset management**: non-source output files (screenshots, reports, PDFs, exports) go in `~/.claude/assets/<type>/`. Prefer `asset.sh register` (handles naming + manifest); direct copy to the right subdirectory is also fine. Full reference: `shared/asset-management.md`

### Behavior

- Prefer read-only exploration before any write operation
- Before any Bash write/delete command, state what you are about to do and why
- Use absolute paths in all output so files are clickable in terminals and IDEs
- When uncertain about a destructive action, stop and ask

### Output

- At the end of every skill run, print a completion box in the
  `~/.claude/conventions/callout-boxes.md` v2 anatomy (render with
  `box done "<skill> run" …` or compose by hand):
  ```
  ┌─ 🏁 done · [skill-name] run ─────────────── [key attr, optional] ──
  │ did       [1-2 sentence summary]
  │ modified  [N files]             created  [N files]
  │ errors    [issues, or none]     stats    [duration · tools · lines]
  │ covered   [what this run checked/did]   skipped  [what it did not, and why]
  │ ▸ [absolute path, one line per file that matters]
  │ → [what the reader should do next, or: nothing needs you]
  └─ ✅ [how the result was verified] ─────────────────────────────────
  ```

  The `covered … skipped …` row is the activation self-report (owner ruling
  2026-08-20): the owner cannot QA a skill they never consciously invoked, so
  every routed run names what it covered and what it skipped in the box itself.
  A run that skipped nothing writes `skipped none`; a silent skip is the defect
  this row exists to prevent.
- All file paths in output must be **absolute**: clickable in terminals and IDEs

### Task Completion Summary

When a **user-defined goal** is completed (not every small edit, only when the user's stated objective is fulfilled), print the same 🏁 box at goal scope:

```
┌─ 🏁 done · [goal description] ─────────────── [key attr, optional] ──
│ did       [1-3 sentence summary]
│ modified  [N files]             created  [N files]
│ errors    [issues, or none]     stats    [files touched · lines]
│ ▸ [absolute path, one line per file that matters]
│ → [what the reader should do next, or: nothing needs you]
└─ ✅ [how the result was verified] ─────────────────────────────────
```

**When to print:** After the final action that resolves what the user asked for: feature implemented, bug fixed, refactor complete, config updated. Do not print for intermediate steps, clarifying questions, or exploratory reads.

---

## 3. Retry Mechanism

When a tool call fails, follow this escalation:

```
Attempt 1 → fail → log the error → retry with same parameters
Attempt 2 → fail → log the error → try an alternative approach
Attempt 3 → fail → STOP. Report full error context to the user and ask how to proceed.
```

**Rules:**

- Never retry more than 3 times for the same logical operation
- Never silently swallow errors: always surface them with context
- If a Bash command fails with a non-zero exit code, treat it as a failure and escalate

---

## 4. Common Tools & Utilities

### Preferred Tool Order

Always use dedicated Claude tools over Bash equivalents:

| Task                   | Use     | Not                        |
| ---------------------- | ------- | -------------------------- |
| Read a file            | `Read`  | `Bash(cat)` / `Bash(head)` |
| Find files by pattern  | `Glob`  | `Bash(find)` / `Bash(ls)`  |
| Search file contents   | `Grep`  | `Bash(grep)` / `Bash(rg)`  |
| Write a new file       | `Write` | `Bash(echo >)`             |
| Patch an existing file | `Edit`  | `Bash(sed)` / `Bash(awk)`  |
| Terminal / system ops  | `Bash`  | - |

### Shared Helper Scripts

Small reusable scripts live in `~/.claude/skills/shared/`. Always use absolute paths when calling them via Bash:

| Script / Reference                     | Purpose                                            | Usage                        |
| -------------------------------------- | -------------------------------------------------- | ---------------------------- |
| `check-path.sh <path>`                 | Exits 1 if the path is forbidden; prints a warning | Before any write operation   |
| `log-run.sh <skill-name> <msg>`        | Appends a timestamped entry to `shared/run.log`    | At skill start and end       |
| `lock-file.sh <action> <path> [skill]` | Acquire/release/check a file lock                  | Before and after every write |
| `doc-naming.md`                        | Datestamp + session ID naming/tagging rules         | Before creating any new file |
| `safe-delete.md`                       | Use `trash` not `rm`; recovery procedures           | Before any file deletion     |
| `asset-management.md`                  | Asset registry via `asset.sh`                       | Creating non-source file output |
| `wal-format.md`                        | WAL session header and action log format            | When writing WAL entries     |

### std::claude::shared Imports

All reusable utilities live in `~/.claude/skills/shared/` (the **std::claude::shared** library). Skills must import from this package rather than copy-pasting utility code.

**Python**: canonical import pattern:
```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/.claude/skills"))
from shared import Banner, Section, Item, tree, kv_line, truncate_path, THEMES
```

**Bash**: always use absolute paths:
```bash
bash ~/.claude/skills/shared/lock-file.sh <action> <path> [skill]
bash ~/.claude/skills/shared/prepend-runtime-note.sh <skill> <tmpfile>
bash ~/.claude/skills/shared/check-path.sh <filepath>
bash ~/.claude/skills/shared/log-run.sh <logfile> <message>
```

**Public exports** (Python `shared.__all__`):
`Banner`, `Section`, `Item`, `tree`, `kv_line`, `truncate_path`, `THEMES`, `__version__`

Full API reference: `~/.claude/skills/shared/README.md`

---

### Interactive UI with `gum`

Every skill **may** (and **should**, where it improves clarity) use `gum` to replace plain-text prompts with structured TUI components. `gum` is a single binary providing blocking interactive widgets for the terminal.

**Install (once):**

```bash
brew install gum
```

**Availability check**: add to any skill that uses gum to fail fast if not installed:

```bash
command -v gum >/dev/null 2>&1 || { echo "gum not installed: run: brew install gum" >&2; exit 1; }
```

**Core components:**

| Component          | Command                                    | Use when                              |
| ------------------ | ------------------------------------------ | ------------------------------------- |
| Single-select list | `gum choose <items...>`                    | User must pick exactly one option     |
| Multi-select list  | `gum choose --no-limit <items...>`         | User picks any number of options      |
| Fuzzy filter       | `<list> \| gum filter`                     | Long list where user wants to search  |
| Text input         | `gum input --placeholder "..."`            | Free-form single-line string          |
| Multiline text     | `gum write --placeholder "..."`            | Free-form multi-line string           |
| Confirm (yes/no)   | `gum confirm "Question?"`                  | Binary decision (exits 0=yes, 1=no)   |
| Spinner            | `gum spin --title "..." -- <cmd>`          | Long-running operation feedback       |
| Styled output      | `gum style --bold --foreground 212 "text"` | Highlighted terminal output           |
| Table display      | `printf "H1\tH2\n...\n" \| gum table`      | Structured data with column alignment |

**When to use gum vs. plain text prompts:**

- Use `gum choose` whenever presenting a fixed list of options: never make the user type one
- Use `gum confirm` for any yes/no gate: replaces `"(yes / no) →"`
- Use `gum filter` when the list has more than ~8 items
- Use `gum spin` for any operation expected to take >3 seconds
- Use plain text only for truly open-ended, unconstrained input

**Full guide:** See `.claude/skills/shared/gum-guide.md` for multi-turn interaction patterns, data visualization techniques, and copy-paste recipes.

#### Styled Output with `gum-tui.sh`

For **non-interactive output** (status messages, tables, panels, dashboards, completion blocks),
always prefer `gum-tui.sh` over raw `gum style` calls. It provides 22 composable functions
that are TTY-safe and zsh-compatible:

```bash
source ~/.claude/skills/shared/gum-tui.sh
gum_header "Skill Name"
gum_table "Col1,Col2" "val1,val2"
gum_success "Done"
gum_complete "skill-name" "Key=Value"
```

**When to use `gum-tui.sh` vs. raw gum:**

- **Use `gum-tui.sh`** for all styled output in Bash tool calls: headers, tables, status
  lines, panels, dashboards, progress counters, completion blocks
- **Use raw gum** only for interactive TTY components (`gum choose`, `gum confirm`, `gum input`)
  that must run in the user's terminal via `! gum ...`

Run `bash ~/.claude/skills/shared/gum-tui.sh list` for the full function reference,
or `bash ~/.claude/skills/shared/gum-tui.sh demo` for a visual showcase.

---

### File Lock Protocol

Every agent **must** use `lock-file.sh` to coordinate file access and prevent races when multiple subagents run in parallel.

**Rules:**

- **Before any `Edit` or `Write` operation:** acquire a lock. If `acquire` exits 1 (locked), do NOT proceed: print the owner info and wait or abort.
- **After every `Edit` or `Write` operation:** release the lock immediately, even if the edit failed.
- **Before any `Read` of a high-contention file** (`runtime-notes.md`, any SKILL.md being improved): run `check`. If locked for writing, print a notice but reads may still proceed.
- **Stale locks** (>5 minutes old) are auto-cleared by the script. If you see a `STALE_LOCK` message, the previous agent likely crashed without releasing: continue safely.
- **At skill startup**, run `bash ~/.claude/skills/shared/lock-file.sh cleanup` to sweep all stale locks left by crashed sessions. This is cheap (one `ls` + age check) and prevents stale locks from accumulating.
- Lock files live in `.claude/skills/shared/locks/`: never commit this directory.
- **Exemption:** a file only one session ever writes needs no lock. `/core-dump`'s
  checkpoint is named per session (`_YYYYMMDD-<session>.claude.md`), so it skips the
  lock; shared files such as `runtime-notes.md` still take one.

**Pattern (wrap every file write):**

```bash
# Acquire
bash ~/.claude/skills/shared/lock-file.sh acquire "relative/path/to/file.md" "my-skill"
# → exits 1 and prints owner if locked; abort the write in that case

# ... perform Edit or Write ...

# Release (always, even on failure)
bash ~/.claude/skills/shared/lock-file.sh release "relative/path/to/file.md" "my-skill"
```

**High-contention files that always require a lock before writing:**

| File                                             | Reason                              |
| ------------------------------------------------ | ----------------------------------- |
| `.claude/skills/runtime-notes.md`                | Appended by every skill at run end  |
| `.claude/skills/shared/run.log`                  | Appended by `log-run.sh`            |
| Any `SKILL.md` being modified by `improve-skill` | Multiple skills targeted in one run |

---

## 5. Verbosity

Skills must narrate their work at every step. The agent must print:

- **Before each tool call:** what it is about to do and why (e.g., "Reading `src/app/api/auth/route.ts` to find session handling logic")
- **Every file scanned:** its relative path and what was found or not found
- **Intermediate results:** counts, matches, decisions (e.g., "Found 14 route files, filtering to 3 that mention `session`")
- **Each decision branch:** why a path was skipped, retried, or escalated

Do not compress or skip intermediate steps in the output. Full chain of thought is required.

### Task Title

The agent must derive a short task title from the user's initial input and update it after every subsequent user message if the scope or focus has shifted. Print the current task title as a bold header in these three moments:

1. **Before halting to ask the user for input** (any `AskUserQuestion` call or blocking prompt)
2. **After completing a major task or a collection of related tasks** (e.g., a phase finishes, a set of files is written, a pipeline step is done)
3. **At the very end of the skill run** (just before or as part of the closing summary)

Format:

```
**Task: [Derived title]**
```

The title must be ≤10 words, imperative or noun-phrase style (e.g., "Generate project index report", "Audit improve-skill SKILL.md"), and updated to reflect any scope changes introduced by user replies.

---

## 6. Timeouts

| Operation               | Limit     | Action if exceeded                    |
| ----------------------- | --------- | ------------------------------------- |
| Any single Bash command | 2 minutes | Stop, report, ask user how to proceed |
| Any HTTP / network call | 5 minutes | Stop, report, ask user how to proceed |

**Exceptions:** The agent may extend these limits only when the process is expected to be long (e.g., `npm install`, large file generation). In that case, it must:

1. Announce the exception before starting ("This command typically takes ~4 minutes: proceeding with extended timeout")
2. State the expected duration
3. Still stop and report if the extended estimate is exceeded

---

## 7. Post-Run Insights

After every skill run, the agent must:

1. **Generate 2–6 insight points**: concrete observations that would make a future run of the same skill faster or more accurate (e.g., "Grepping for `useSession` directly was faster than tracing from the route file")
2. **Print the insights** to the user as the final section of the run output
3. **Write the entry to a temp file**, then call `prepend-runtime-note.sh`: it handles lock acquire, atomic prepend, and lock release automatically:

   ```bash
   cat > /tmp/runtime-note-entry.md << 'ENTRY'
   [formatted entry: see template below]
   ENTRY

   bash ~/.claude/skills/shared/prepend-runtime-note.sh "<skill-name>" /tmp/runtime-note-entry.md
   ```

```markdown
## [Skill Name]: [Brief description of what was run]: [YYYY-MM-DD HH:MM]

**Purpose:** [One sentence: what this run was trying to accomplish]

**Insights:**

1. [point]
2. [point]
   ...

---
```

If `.claude/skills/runtime-notes.md` does not exist, create it with a header before writing the first entry.

### Runtime Notes Rotation

When `runtime-notes.md` exceeds **50 entries**, archive older entries to keep the active file fast to load:

1. Count entries (each starts with `## `)
2. Keep the newest 50 in `runtime-notes.md`
3. Move the rest to `runtime-notes-archive-YYYY-QN.md` (e.g., `runtime-notes-archive-2026-Q1.md`) in the same directory
4. Preserve the file header in both files
5. Verify: original count = kept + archived

This prevents context window bloat: a 1,000-entry file costs 30-50K tokens per session load.

### Project CLAUDE.md

Every project with **10+ sessions** in runtime notes should have a `CLAUDE.md` at its root (next to `package.json` or equivalent). This file provides session-start context so agents don't re-discover conventions from scratch each time.

Required sections: project description, tech stack, directory conventions, key gotchas. Keep under 100 lines.

---

## Intake: how skills fit together

Before its first real step, every skill runs the five checks in
`~/.claude/skills/shared/intake.md`: right skill, what they meant, whether the premise
holds, whether a cheap look would change the plan, ask or assume. They apply even when
a SKILL.md does not mention them. A one-step ask skips them.

- A skill that takes work from the owner names its guide and its neighbours in Step 0:
  ``**Intake:** run `~/.claude/skills/shared/intake.md` with guide `<name>`, or carry the
  `INTAKE` block you were handed. Fit: <when another skill is the better one>.``
- A skill that hands work on passes the `INTAKE` block with it, so nothing is asked twice.
- A new kind of work adds a guide to that file, not a page of advice to one skill.

---

## Preamble Template

Every SKILL.md workflow must begin with this section:

```markdown
## Step 0: Load Shared Guidelines and Runtime Context

Read the shared guidelines: `<project>/.claude/skills/GUIDELINES.md` if the project
has one, otherwise the global default `~/.claude/skills/GUIDELINES.md` (most projects
have no local copy; use the global one and say so in one line, never skip the rules).
Apply all rules: forbidden paths, retry logic, tool preferences, verbosity, timeouts,
post-run insights, and the **file lock protocol**: for the entire duration of this
skill run before proceeding.

Also read `.claude/skills/runtime-notes.md` for past run history relevant to this skill.
If it does not exist yet, continue without it.

> Lock hygiene: run `bash ~/.claude/skills/shared/lock-file.sh cleanup` once at skill start
> to clear any stale locks from crashed sessions. Then acquire a lock via `lock-file.sh
> acquire` before every Edit/Write, and release it immediately after. Never write to
> `runtime-notes.md` or any SKILL.md without holding its lock.
```

---

## 8. Skill Frontmatter Reference

The fields Claude Code reads (the full list, from the skills docs at
https://code.claude.com/docs/en/skills, confirmed 2026-08-19): `name`, `description`,
`when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`,
`user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `context`,
`agent`, `background`, `hooks`, `paths`, `shell`, `metadata`, `license`,
`compatibility`. Anything else is silently ignored, so a misspelled field is a no-op
(this house carried `user-invokable` for months). `scripts/skill-lint.sh` checks the
names.

| Field                      | Required                  | Notes                                                                  |
| -------------------------- | ------------------------- | ---------------------------------------------------------------------- |
| `name`                     | No (defaults to dir name) | Lowercase, hyphens only. Becomes the `/command`                        |
| `description`              | Recommended               | How Claude decides when to auto-invoke. Verb + input + output + "Use when ...". **Capped at 300 characters** (the roster has a budget; see below) |
| `argument-hint`            | No                        | `<required>` vs `[optional]` syntax; under 120 characters              |
| `user-invocable`           | No                        | `false` = background knowledge only; not in `/` menu                   |
| `allowed-tools`            | No                        | Tools auto-approved when this skill is active (`Agent`, not the old `Task`) |
| `disable-model-invocation` | No                        | `true` = Claude cannot auto-trigger; use for deploy/commit/push skills |
| `context`                  | No                        | `fork` = runs in isolated subagent context; keeps main context clean   |
| `model`                    | No                        | Override model for this skill                                          |

**When to use `disable-model-invocation: true`:** Any skill with side effects: deploys, commits, git push, sending messages. Prevents accidental auto-invocation.

**When to use `context: fork`:** Heavy exploration skills (`/pr-review`, `/arch-qa`, `/project-index`) that scan many files. Keeps main conversation context clean.

**The description budget.** Claude Code loads every skill's name and description into
context within a budget of 1% of the context window. When the listing overflows it
keeps every name and drops the descriptions of the least-invoked skills first, so a
rarely used skill with a long description is invisible to model routing. That is why
the description is capped here and why `settings.json` sets
`skillListingBudgetFraction`. The cap is a forcing function on the critical part; the
skill body is unbounded (owner ruling 2026-08-19): a skill may be long when the model
has to evaluate a lot before acting, and short when it does not.

---

## 9. Internal Context File Convention

When a skill generates a file intended as **internal agent context** (session checkpoints, hand-off notes, intermediate state files), follow this naming convention:

- **Prefix:** filename must start with `_`
- **Suffix:** filename must end with `.claude.md`
- **Pattern:** `_<descriptive-name>.claude.md`

**Datestamped naming & session tagging:** All agent-created files must follow the naming and tagging rules in **`shared/doc-naming.md`**. Key points:
- Point-in-time files (checkpoints, plans, research) get a `YYYYMMDD-` prefix and a `<!-- sessions: [id] -->` tag
- Living docs (WAL, runtime-notes, indexes) do not get datestamped
- Core-dump checkpoints use `_YYYYMMDD-<session-id>.claude.md` with a `_checkpoint.claude.md` symlink

**Examples:**

| Purpose                           | Filename                              |
| --------------------------------- | ------------------------------------- |
| Session checkpoint for `/catchup` | `_20260331-fix-auth-3b.claude.md` (+ `_checkpoint.claude.md` symlink) |
| Design decisions hand-off         | `_20260331-decisions.claude.md`       |
| File reference index              | `_20260331-file-refs.claude.md`       |

**Rules:**

- Never use bare names like `checkpoint.md` or `notes.md` for agent-generated context files
- These files live in the project root alongside `.claude/` unless a skill explicitly scopes them elsewhere
- The `_` prefix signals "agent-generated internal file" and the `.claude.md` suffix prevents confusion with project documentation
- Full reference: `~/.claude/skills/shared/doc-naming.md`

---

## 10. Writing the documents a skill produces

A skill's phases are named for the agent running them. The document that comes
out is read by someone who has never seen the skill. These are different
audiences and the second one is the one that matters.

Before emitting any document a person will read:

1. **Name the reader in one line**, to yourself. A teammate reviewing a change, a
   future session resuming work, and the owner deciding something are three
   different readers and want three different registers.
2. **The first sentence says what the thing IS**, in terms that reader already
   has, before any sentence of rationale. Rationale goes in paragraph two.
3. **Section titles name their contents**, not the step that produced them. A
   title is a navigation target: the reader is scanning for the section that
   answers their question. Never emit the word "Phase" into a document.
4. **Table headers name the data in the column**, as a noun phrase. "Check that
   flips" and "Must still hold" are clauses; "Check" and "Requirement" are headers.
5. **A metaphor is not a defined term.** If a word does real work in the document
   (altitude, ladder, skeleton, embryo, lane), either it is defined where it is
   first used or it is replaced with the thing it stands for.

The full catalogue of tells, with worked before-and-after rewrites, is
`~/.claude/conventions/doc-writing.md`. Read it before authoring anything longer
than a page. `python3 ~/.claude/scripts/style/prose-lint.py <file>` checks the
word-level half; it does not check any of the five points above.

---

## Skill Authoring Conventions

When **creating a new skill**, follow these conventions (the `/create-skill` wizard
applies them; `scripts/skill-lint.sh` checks them on every SKILL.md write):

1. **Check existing skills first**: `bash ~/.claude/scripts/skills-index.sh` then read `skills/00-index.md`; enhance or compose rather than duplicate.
2. **Use the four-phase skeleton**: Information Gathering → Planning → Execution → Testing/Verification (in whatever order, however many iterations). Length is unbounded; altitude is not: procedure and heuristics, not essays.
3. **Always include `## Brief`** immediately after frontmatter, under eight lines.
4. **Frontmatter uses the real field names** (§8) with `user-invocable`, a capped description, and `Agent` not `Task` in `allowed-tools`.
5. **Absolute paths only.** Global skills write to `~/.claude/skills/<name>/`; a relative `.claude/skills/...` resolves one level too deep when CWD is the gcc and `block-nested-claude.sh` refuses it.
6. **Carry a `## Validation` rubric**: what to check and how, suited to what this skill's efficacy actually is (context retention, prose and structure, useful ratio, ...). A rubric, not worked examples: the agent over-indexes on examples (owner, 2026-08-19).
7. **Name the intake guide** in Step 0 when the skill takes work from the owner (see Intake above); `scripts/tests/skill-refs.test.sh` checks that the guide exists.
8. **End with the two ledger steps**: a runtime note (§7) and `bash ~/.claude/scripts/skill-log.sh record <name> ...`, so the skill has an efficacy trail.
9. **Regenerate the index** after writing: `bash ~/.claude/scripts/skills-index.sh`.
10. **Run Prettier** on every file written or modified during the run: `npx prettier --write <filepath>`.

A USAGE.md is optional; nothing routes on it. Do not write one unless the skill has a
real quick-reference need.

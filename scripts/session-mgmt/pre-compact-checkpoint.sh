#!/usr/bin/env bash
# PreCompact hook: comprehensive checkpoint before compaction
# Shell-equivalent of /core-dump mini: captures all structured state that
# can be derived without LLM analysis of the conversation.
#
# Writes:
#   _precompact-checkpoint.claude.md: rich snapshot (this script)
#   _checkpoint.claude.md: symlink → above, only when no /core-dump
#                                       already holds that pointer
#   .claude/wal.jsonl: one checkpoint row appended (the project's, else ~/.claude's)
#
# Fires on BOTH auto-compaction and manual /compact

set -uo pipefail

input=$(cat)
trigger=$(echo "$input" | jq -r '.trigger // "unknown"')
cwd=$(echo "$input" | jq -r '.cwd // empty')
session_id=$(echo "$input" | jq -r '.session_id // empty')

if [[ "$trigger" == "auto" ]]; then
  echo "⚠️  AUTO-COMPACTION: Writing comprehensive checkpoint before compaction." >&2
else
  echo "📋 MANUAL COMPACT: Writing comprehensive checkpoint before compaction." >&2
fi

# ── 1. Write WAL CHECKPOINT ──────────────────────────────────────────────────
# A session in ~/.claude itself uses the global log; .claude/wal.jsonl under it would be a second one nobody reads.
project_wal="$cwd/.claude/wal.jsonl"
[[ "$cwd" == "$HOME/.claude" ]] && project_wal="$HOME/.claude/wal.jsonl"
wal_file="$HOME/.claude/wal.jsonl"
[[ -n "$cwd" && -f "$project_wal" ]] && wal_file="$project_wal"
WAL_FILE="$wal_file" bash "$HOME/.claude/scripts/wal/wal.sh" checkpoint "${session_id:-compact}" \
  "[see above: $trigger compaction fired, preserving state]" "" \
  "Compaction imminent ($trigger trigger)" "Continue from this checkpoint after compaction" "" \
  "Compaction fired ($trigger): if auto, consider delegating heavy subtasks to subagents (context: fork)" \
  2>/dev/null && echo "  WAL checkpoint written to $wal_file" >&2

# The newest checkpoint row in the first WAL that has one, as one JSON line.
last_wal_checkpoint() {
  local f
  for f in "$project_wal" "$HOME/.claude/wal.jsonl"; do
    [[ -f "$f" ]] || continue
    tail -n 20000 "$f" | jq -cR 'fromjson? | select(.kind == "checkpoint")' 2>/dev/null | tail -n 1
    return
  done
}

# ── 2. Gather structured data ─────────────────────────────────────────────────

# --- Session stats ---
sid_short="${session_id:0:8}"
turn_count="unknown"
TURN_FILE="/tmp/claude-turns-${sid_short}"
[[ -f "$TURN_FILE" ]] && turn_count=$(cat "$TURN_FILE" 2>/dev/null | tr -d '[:space:]') || true

tool_count="unknown"
TOOL_FILE="/tmp/claude-tools-${PPID}"
[[ -f "$TOOL_FILE" ]] && tool_count=$(grep '^_total=' "$TOOL_FILE" 2>/dev/null | cut -d= -f2) || true

# --- Git data ---
recent_files=""
git_diff_stat=""
recent_commits=""
current_branch=""
if [[ -n "$cwd" ]] && command -v git >/dev/null 2>&1; then
  cd "$cwd" 2>/dev/null || true
  current_branch=$(git -c core.useBuiltinFSMonitor=false branch --show-current 2>/dev/null) || true
  recent_files=$(git diff --name-only HEAD 2>/dev/null | head -20) || true
  [[ -z "$recent_files" ]] && recent_files=$(git diff --name-only 2>/dev/null | head -20) || true
  git_diff_stat=$(git diff --stat HEAD 2>/dev/null | tail -5) || true
  recent_commits=$(git log --oneline -8 2>/dev/null) || true
  cd - >/dev/null 2>&1 || true
fi

# Format recent files as markdown list
recent_files_md="- _(no git changes detected: check WAL for file references)_"
if [[ -n "$recent_files" ]]; then
  recent_files_md=""
  while IFS= read -r f; do
    recent_files_md+="- \`${f}\`"$'\n'
  done <<< "$recent_files"
fi

# --- Last WAL checkpoint block ---
wal_checkpoint_block=$(last_wal_checkpoint | jq -r '"Checkpoint \(.ts)\nGoal: \(.goal // "")\nDone: \((.done // []) | join("; "))\nCurrent: \(.current // "")\nNext: \(.next // "")\nBlockers: \((.blockers // []) | join("; "))\nLearnings: \((.learnings // []) | join("; "))"' 2>/dev/null) || true

# --- Active scratchpad plan ---
scratchpad_content=""
scratchpad_source=""
if [[ -n "$cwd" && -d "$cwd/.claude/scratchpad" ]]; then
  latest_plan=$(ls -t "$cwd/.claude/scratchpad"/*.md 2>/dev/null | head -1) || true
  if [[ -n "$latest_plan" ]]; then
    scratchpad_content=$(head -60 "$latest_plan" 2>/dev/null) || true
    scratchpad_source=$(basename "$latest_plan")
  fi
fi

# --- Recent runtime notes (last session entry) ---
runtime_notes_excerpt=""
for notes_path in "$cwd/.claude/skills/runtime-notes.md" "$HOME/.claude/skills/runtime-notes.md"; do
  if [[ -f "$notes_path" ]]; then
    # Grab first 40 lines (most recent session entry)
    runtime_notes_excerpt=$(head -40 "$notes_path" 2>/dev/null) || true
    break
  fi
done

# --- User goals from previous checkpoint ---
# _checkpoint.claude.md is a symlink that, with concurrent same-dir sessions, can
# point at ANOTHER session's checkpoint (multi-agent audit 2026-07-09). So flag
# whether it actually belongs to THIS session; a cross-session goal must not be
# presented as the current one (the stale-goal bug: props 140836 + 141219).
prev_goal=""
prev_goal_is_current="unknown"
prev_checkpoint="${cwd:-$HOME/.claude}/_checkpoint.claude.md"
if [[ -f "$prev_checkpoint" ]]; then
  prev_goal=$(awk '/^## Initial Goal/{found=1; next} /^## /{if(found) exit} found{print}' "$prev_checkpoint" 2>/dev/null | head -10) || true
  prev_goal=$(echo "$prev_goal" | sed '/^$/d') || true
  # Session-match via the checkpoint's own `<!-- sessions: id@date -->` tag.
  if [[ -n "$session_id" ]]; then
    ck_sessions=$(grep -m1 '<!-- sessions:' "$prev_checkpoint" 2>/dev/null) || true
    if [[ -n "$ck_sessions" ]]; then
      [[ "$ck_sessions" == *"$session_id"* ]] && prev_goal_is_current="yes" || prev_goal_is_current="no"
    fi
  fi
fi

# --- User goals from WAL ---
wal_goal=""
for wal_path in "$project_wal" "$HOME/.claude/wal.jsonl"; do
  if [[ -f "$wal_path" ]]; then
    # The newest checkpoint goal a person wrote (the compaction rows above say
    # only "see above"), else the newest session_start's intent.
    wal_goal=$(tail -n 20000 "$wal_path" | jq -rR 'fromjson? | select(.kind == "checkpoint" and ((.goal // "") | startswith("[") | not)) | .goal' 2>/dev/null | tail -n 1) || true
    if [[ -z "$wal_goal" ]]; then
      wal_goal=$(tail -n 20000 "$wal_path" | jq -rR 'fromjson? | select(.kind == "session_start") | (.intent // .user // empty)' 2>/dev/null | tail -n 1) || true
    fi
    break
  fi
done

# --- Session todos from scratchpad ---
session_todos=""
if [[ -n "$cwd" && -d "$cwd/.claude/scratchpad" ]]; then
  # Look for unchecked todo items across scratchpad files
  for sp_file in "$cwd/.claude/scratchpad"/*.md; do
    [[ -f "$sp_file" ]] || continue
    todos=$(grep -n '^\s*- \[ \]' "$sp_file" 2>/dev/null | head -10) || true
    if [[ -n "$todos" ]]; then
      sp_name=$(basename "$sp_file")
      session_todos+="### $sp_name"$'\n'
      session_todos+="$todos"$'\n'$'\n'
    fi
  done
fi

# --- Todos from task system (if temp file exists) ---
task_todos=""
TASK_FILE="/tmp/claude-tasks-${sid_short}"
if [[ -f "$TASK_FILE" ]]; then
  task_todos=$(cat "$TASK_FILE" 2>/dev/null) || true
fi

# --- Pending items, for the ## Pending Items contract heading ---
# /catchup validates this file against the same four-heading parse contract a
# /core-dump must satisfy (scripts/checkpoint/validate-checkpoint.sh). Before
# 2026-08-16 this writer emitted none of them, so every post-compact resume that
# reached for the precompact file got a FAIL and fell back to a partial read.
# The section must therefore be UNCONDITIONAL: an empty todo list is a legitimate
# state, and skipping the heading would break the contract exactly when a session
# had nothing queued.
pending_md=""
if [[ -n "$task_todos" ]]; then
  pending_md="**Live Task list** (source of truth, survives /clear):

\`\`\`
$task_todos
\`\`\`"
fi
if [[ -n "$session_todos" ]]; then
  pending_md="${pending_md:+$pending_md

}**Workspace todos** (\`session-notes\`, human-curated):

$session_todos"
fi
[[ -n "$pending_md" ]] || pending_md="- _(no tasks or workspace todos captured at compaction: run \`TaskList\` after resume)_"

# --- Workspace session-notes (the live Todos/Notes/Decisions that survive /clear) ---
# The richest semantic source: sync-todos mirrors the live Task list into it and
# the human keeps Notes/Decisions there. Prefer this session's own file
# (multi-session safe), falling back to the _active.md symlink.
workspace_notes=""
workspace_source=""
workspace_skipped=""
if [[ -n "$cwd" ]]; then
  notes_dir="$cwd/.claude/session-notes"
  { [[ "$cwd" == "$HOME/.claude" ]] || [[ "$cwd" == */.claude ]]; } && notes_dir="$cwd/session-notes"
  notes_file=""
  if [[ -n "$session_id" && -f "$notes_dir/${session_id}.md" ]]; then
    notes_file="$notes_dir/${session_id}.md"
  elif [[ -f "$notes_dir/_active.md" ]]; then
    # _active.md is shared by every session in the directory, so it can point at
    # ANOTHER session's doc, whose Todos then land in this snapshot as if they were
    # ours (sys-monitor, 2026-09-07: a June session's 80 done items inside a killed
    # session's stub). Fold it in only when it resolves to this session's own doc.
    act_target=$(basename "$(readlink "$notes_dir/_active.md" 2>/dev/null || echo "")")
    if [[ -z "$session_id" || "$act_target" == "${session_id}.md" ]]; then
      notes_file="$notes_dir/_active.md"
    else
      workspace_skipped="_active.md points at ${act_target:-a plain file}, not this session's doc (${session_id}.md is absent); nothing folded in, so the Todos below are the live task list only"
    fi
  fi
  if [[ -n "$notes_file" ]]; then
    workspace_notes=$(head -100 "$notes_file" 2>/dev/null) || true
    workspace_source=$(basename "$(readlink "$notes_file" 2>/dev/null || echo "$notes_file")")
  fi
fi

# ── 3. Write comprehensive checkpoint file ────────────────────────────────────
dump_dir="${cwd:-$HOME/.claude}"
# A project whose root cannot hold `_`-prefixed files (an unpacked Chrome
# extension refuses to load with one) redirects checkpoints by touching
# <root>/.claude/checkpoints-in-dot-claude. Its /core-dump writes there too.
if [[ -n "${cwd:-}" && -e "$cwd/.claude/checkpoints-in-dot-claude" ]]; then
  dump_dir="$cwd/.claude"
fi
dump_file="$dump_dir/_precompact-checkpoint.claude.md"

{
  cat << HEADER
# Pre-Compaction Checkpoint: $(date -Iseconds)

<!-- sessions: ${session_id:+${session_id}@$(date +%Y-%m-%d)} -->

> Auto-generated by PreCompact hook ($trigger trigger).
> Shell-equivalent of /core-dump mini. Resume with: /catchup
> A full LLM-written checkpoint is the owner's call (/core-dump); do not run it on your own.

## Session Stats

| Field        | Value |
|--------------|-------|
| Trigger      | $trigger |
| Session ID   | ${session_id:-unknown} |
| Branch       | ${current_branch:-unknown} |
| Turns        | ${turn_count:-unknown} |
| Tools used   | ${tool_count:-unknown} |
| Timestamp    | $(date -Iseconds) |

## Initial Goal

> **Authoritative current state = the Workspace Notes section below** (session-id
> keyed, this session's own doc). The two goal lines here are best-effort text
> scrapes that can belong to a PRIOR session: verify against Workspace Notes
> before resuming, don't lead with them.

**From WAL (may be a prior session's goal: verify):** ${wal_goal:-_(no WAL session header found)_}
**From previous checkpoint$([[ "$prev_goal_is_current" == "no" ]] && echo ": ⚠ belongs to a DIFFERENT session, likely stale" || { [[ "$prev_goal_is_current" == "yes" ]] && echo ": confirmed this session"; }):** ${prev_goal:-_(no prior checkpoint goal found)_}

> If these differ from each other or from Workspace Notes, trust Workspace Notes
> (it is keyed to this session); the scrapes above may be a prior session's goal.

## Working Directory

\`$cwd\`

## Current Expectation

After compaction, run \`/catchup\`: it will:
1. Check WAL for the last CHECKPOINT block (fast path)
2. Fall back to this file for structured state
3. Load targeted file context from pending items
4. Ask which pending item to resume

## Pending Items

$pending_md

---

## Agent Actions

### Recently modified files

$recent_files_md
HEADER

  if [[ -n "$workspace_notes" ]]; then
    echo "## Workspace Notes: live, survives /clear (\`$workspace_source\`)"
    echo
    echo "> Todos/Notes/Decisions for this session. The Task list is mirrored here"
    echo "> by sync-todos; this is the primary thing to restore after compaction."
    echo
    echo "$workspace_notes"
    echo
  elif [[ -n "$workspace_skipped" ]]; then
    echo "## Workspace Notes"
    echo
    echo "> $workspace_skipped"
    echo
  fi

  if [[ -n "$git_diff_stat" ]]; then
    echo "## Git Diff Summary"
    echo
    echo '```'
    echo "$git_diff_stat"
    echo '```'
    echo
  fi

  if [[ -n "$recent_commits" ]]; then
    echo "## Recent Commits"
    echo
    echo '```'
    echo "$recent_commits"
    echo '```'
    echo
  fi

  if [[ -n "$wal_checkpoint_block" ]]; then
    echo "## Last WAL Checkpoint"
    echo
    echo '```'
    echo "$wal_checkpoint_block"
    echo '```'
    echo
  fi

  if [[ -n "$scratchpad_content" ]]; then
    echo "## Active Scratchpad Plan (\`$scratchpad_source\`)"
    echo
    echo '```'
    echo "$scratchpad_content"
    echo '```'
    echo
  fi

  if [[ -n "$runtime_notes_excerpt" ]]; then
    echo "## Recent Runtime Notes"
    echo
    echo '```'
    echo "$runtime_notes_excerpt"
    echo '```'
    echo
  fi

  # Session todos and agent tasks used to be emitted here as their own H2s. They
  # now feed ## Pending Items near the top, which is where the parse contract
  # expects them; repeating them here would just duplicate the same lists.

  cat << FOOTER

## Additional Context Sources

- **WAL:** \`.claude/wal.jsonl\`: full action log with checkpoints
- **Scratchpad:** \`.claude/scratchpad/\`: in-progress plans and learnings
- **Tasks:** run \`TaskList\` for pending agent tasks

---

_Auto-generated by pre-compact-checkpoint.sh ($trigger trigger)._
_Not a substitute for /core-dump (no LLM analysis of conversation history)._
FOOTER
} > "$dump_file"

echo "  Checkpoint written to $dump_file" >&2

# ── 4. Symlink _checkpoint.claude.md → _precompact-checkpoint.claude.md ──────
# /catchup defaults to _checkpoint.claude.md: this makes it find our file, but
# only when nothing better holds the pointer. A pointer already on a real
# /core-dump stays there at ANY age: a shell scrape is never the better resume
# source, and this snapshot is reachable by its own name and its own index
# entry. The 30-minute window that used to live here let a killed session's
# stub shadow an 11-hour-old core-dump (sys-monitor, 2026-09-07, ledger 4), and
# a symlink to a stub is exactly what a resumer trusts most.
symlink="$dump_dir/_checkpoint.claude.md"
skip_link=""
cur_target=""
if [[ -e "$symlink" && ! -L "$symlink" ]]; then
  # A REGULAR file at this path is not ours to destroy (hand-authored note,
  # foreign artifact). ln -sf would unlink it silently; skip and warn instead.
  skip_link=1
  cur_target="(regular file, not a symlink: left untouched)"
fi
if [[ -L "$symlink" ]]; then
  cur_target=$(readlink "$symlink" 2>/dev/null) || true
  if [[ -n "$cur_target" && "$cur_target" != "_precompact-checkpoint.claude.md" ]]; then
    abs_target="$cur_target"
    [[ "$abs_target" != /* ]] && abs_target="$dump_dir/$cur_target"
    # A dangling link (the dump was moved or trashed) is free to retarget.
    [[ -f "$abs_target" ]] && skip_link=1
  fi
fi
if [[ -n "$skip_link" ]]; then
  echo "  _checkpoint.claude.md stays on $cur_target (a core-dump outranks this snapshot; resume it by name: _precompact-checkpoint.claude.md)" >&2
else
  ln -sf "_precompact-checkpoint.claude.md" "$symlink" 2>/dev/null || true
  echo "  Symlink: $symlink → _precompact-checkpoint.claude.md" >&2
fi

# ── 5. Preservation instructions for the compaction summary ───────────────────
echo "" >&2
echo "CRITICAL: Include these in your compaction summary:" >&2
echo "  • All modified file paths with line numbers" >&2
echo "  • All pending task IDs and their status" >&2
echo "  • The current goal and what step you're on" >&2
echo "  • Any architectural decisions made this session" >&2
echo "  • The session ID: ${session_id:-unknown}" >&2
echo "  • Test commands that were working" >&2
echo "  • User-specified constraints or preferences" >&2
echo "" >&2
echo "After compaction, run: /catchup" >&2
echo "  (reads $symlink via WAL fast path or checkpoint file)" >&2

# ── 5b. Measure the prose this hook just wrote (log only, never blocks) ──────
# A hook writes this file, and PreToolUse only sees an agent's Write/Edit, so no
# prose gate has ever inspected a checkpoint. Across 122 post-gate checkpoints
# that left 388 connective dashes the write gate would have blocked. This does
# not gate: a compaction snapshot has no fallback floor, so refusing to write one
# loses the session's state entirely. It measures, so the surface stops being dark.
if [[ -f "$dump_file" ]] && command -v python3 >/dev/null 2>&1; then
  _pl=$(python3 "$HOME/.claude/scripts/style/prose-lint.py" --json "$dump_file" 2>/dev/null) || _pl=""
  if [[ -n "$_pl" ]]; then
    mkdir -p "$HOME/.claude/logs"
    printf '{"ts":"%s","session":"%s","file":"%s","lint":%s}\n' \
      "${ts:-$(date +%H:%M)}" "${session_id:-unknown}" "$dump_file" "$_pl" \
      >> "$HOME/.claude/logs/checkpoint-prose.jsonl" 2>/dev/null || true
  fi
fi

# ── 6. Asset cleanup (non-blocking) ──────────────────────────────────────────
bash "$HOME/.claude/assets/asset.sh" cleanup >/dev/null 2>&1 || true

# ── 7. Register in checkpoints/index.jsonl (smart-skip + replace-latest) ─────
# Why: without this, /catchup --auto from a fresh session can't find pre-compact
# checkpoints. Smart-skip prevents shadowing a fresh /core-dump (guard 30min)
# and replace-latest ensures only ONE precompact entry per session at any time.
sid_short="${session_id:0:8}"
# kind defaults to precompact; the SessionEnd wrapper overrides it so /catchup's
# index distinguishes "session ended" snapshots from "about to compact" ones.
cp_kind="${PRECOMPACT_KIND_OVERRIDE:-precompact}"
"$HOME/.claude/scripts/checkpoint/write.sh" \
  --session-id        "${session_id:-unknown}" \
  --project-root      "${cwd:-$HOME/.claude}" \
  --checkpoint-path   "$dump_file" \
  --kind              "$cp_kind" \
  --mode              replace-latest \
  --guard-newer-than  1800 \
  --name              "${cp_kind}-${sid_short}" \
  --summary           "Auto ${cp_kind} (${trigger}): shell-only structural snapshot, no LLM synthesis" \
  >/dev/null 2>&1 || true

exit 0

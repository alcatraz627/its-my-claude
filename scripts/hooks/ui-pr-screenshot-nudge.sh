#!/usr/bin/env bash
# Makes sure a pull request that changes how a screen looks shows the reviewer a picture of
# it, or says in one line why it has none. The earlier form was a one-time suggestion and
# UI pull requests kept going out bare, so it now holds the call (owner, 2026-12-04).
#
# PreToolUse on Bash and on the GitHub MCP create and update pull request tools.
#   Refuses  `gh pr create`, and a `gh pr edit` that rewrites the body, when the diff
#            touches UI files and the body has no image and no `Screenshots: none, <why>`.
#   Reminds  once: a `gh pr edit` that leaves a bare body alone; a body with more than six
#            images; a `git push` of UI changes to a pull request that already shows images.
# Format, limits and hosting: ~/.claude/conventions/pr-screenshots.md
# Mute: touch ~/.claude/.no-ui-pr-screenshot-nudge
# Test: bash ~/.claude/scripts/hooks/ui-pr-screenshot-nudge.test.sh
[ "${UI_PR_SCREENSHOT_NUDGE_OFF:-0}" = "1" ] && exit 0
[ -f "$HOME/.claude/.no-ui-pr-screenshot-nudge" ] && exit 0
input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
command -v git >/dev/null 2>&1 || exit 0

MAX_IMAGES=6
GUIDE="~/.claude/conventions/pr-screenshots.md"
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
carries_image() { rg -q '!\[[^]]*\]\(|<img\b|https?://\S+\.(png|jpe?g|gif|webp|svg)\b' 2>/dev/null; }
# The line that says no screenshot is needed, with a reason after it.
carries_waiver() { rg -qi 'screenshots?\s*:\s*(none|pending)\b[\s,.:;(-]+\S' 2>/dev/null; }
count_images() { rg -o '!\[[^]]*\]\(|<img\b' 2>/dev/null | wc -l | tr -d ' '; }
gh_bin="${UI_PR_NUDGE_GH:-gh}"
# gh_run ARGS...: run gh with a short cap, in the session's directory, quietly.
gh_run() {
  command -v "$gh_bin" >/dev/null 2>&1 || return 1
  if command -v timeout >/dev/null 2>&1; then (cd "$cwd" && timeout 8 "$gh_bin" "$@" 2>/dev/null)
  else (cd "$cwd" && "$gh_bin" "$@" 2>/dev/null); fi
}
# What counts as a UI file matches ui-brief-nudge.sh: pages, styles and component files;
# plain JS only inside a folder that holds pages. Reads file names on stdin.
touches_ui() {
  local f p
  while IFS= read -r f; do
    p="/$f"
    case "$p" in
      */node_modules/*|*/dist/*|*/build/*|*/.next/*|*/vendor/*|*/coverage/*|*.test.*|*.spec.*|*.min.*|*/tests/*|*/__tests__/*|*/fixtures/*|*/.claude/output/*|*/assets/reports/*|*/scratchpad/*) continue ;;
      *.html|*.htm|*.css|*.scss|*.jsx|*.tsx|*.vue|*.svelte) return 0 ;;
      */page/*.js|*/pages/*.js|*/public/*.js|*/static/*.js|*/views/*.js|*/components/*.js|*/ui/*.js) return 0 ;;
    esac
  done
  return 1
}

cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
[ -n "$cwd" ] && [ -d "$cwd" ] || cwd=$PWD
agent=$(printf '%s' "$input" | jq -r '.agent_id // "main"' 2>/dev/null)
sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
marks="$HOME/.claude/state/ui-pr-screenshot-nudged"

log() { CLAUDE_SESSION_ID="$sid" bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook ui-pr-screenshot-nudge --action "$1" --heeded unknown >/dev/null 2>&1 || true; }
# remind KEY MESSAGE: say it once per key in a session, as context the call still runs with.
remind() {
  [ -n "$sid" ] || exit 0
  local key; key=$(printf '%s|%s|%s' "$sid" "$agent" "$1" | shasum | cut -c1-16)
  [ -f "$marks/$key" ] && exit 0
  mkdir -p "$marks" 2>/dev/null; touch "$marks/$key" 2>/dev/null
  jq -cn --arg c "$2" '{hookSpecificOutput:{hookEventName:"PreToolUse", additionalContext:$c}}'
  log nudge
  exit 0
}
refuse() {
  jq -cn --arg c "$1" '{hookSpecificOutput:{hookEventName:"PreToolUse", permissionDecision:"deny", permissionDecisionReason:$c}}'
  log block
  exit 0
}

files="" explicit="" slug="" branch="" body="" writes_body="" verb=""
case "$tool" in
  Bash)
    cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
    [ -n "$cmd" ] || exit 0
    # Look for the command only where a command starts, with quoted text blanked, so a commit
    # message or a PR body that mentions `gh pr create` never fires it.
    bare=$(printf '%s' "$cmd" | tr '\n' '\001' | sed -E "s/'[^']*'/''/g; s/\"([^\"\\\\]|\\\\.)*\"/\"\"/g" | tr '\001' ';')

    verb=$(printf '%s' "$bare" | rg -o '(^|[;&|(]\s*)(\S*/)?gh(\s+(-R|--repo)\s+\S+)?\s+pr\s+(create|edit)\b' 2>/dev/null | head -1 | awk '{print $NF}')
    if [ -z "$verb" ] && printf '%s' "$bare" | rg -q '(^|[;&|(]\s*)(\S*/)?git(\s+-C\s+\S+)?\s+push\b' 2>/dev/null; then
      # A push to a pull request that already shows screenshots: they may now be out of date.
      dir=$(printf '%s' "$bare" | rg -o 'git\s+-C\s+\S+' 2>/dev/null | head -1 | awk '{print $3}')
      [ -n "$dir" ] && [ -d "$dir" ] && cwd=$dir
      git -C "$cwd" rev-parse --verify --quiet '@{u}' >/dev/null 2>&1 || exit 0
      git -C "$cwd" diff --name-only '@{u}..HEAD' 2>/dev/null | touches_ui || exit 0
      pr=$(gh_run pr view --json number,state,body) || exit 0
      [ "$(printf '%s' "$pr" | jq -r '.state // empty' 2>/dev/null)" = "OPEN" ] || exit 0
      printf '%s' "$pr" | jq -r '.body // empty' 2>/dev/null | carries_image || exit 0
      num=$(printf '%s' "$pr" | jq -r '.number' 2>/dev/null)
      head=$(git -C "$cwd" rev-parse HEAD 2>/dev/null)
      remind "push|$cwd|$head" "Pull request #$num shows screenshots and this push changes UI files. For each image, ask whether this push changes what is in the frame. If it does, capture it again and replace the link in the description; if not, leave it. Say in your reply which images you replaced, or that none needed it. Guide: $GUIDE"
    fi
    [ -n "$verb" ] || exit 0
    body_file=$(printf '%s' "$cmd" | rg -o -- '(--body-file|-F)[ =]\S+' 2>/dev/null | head -1 | sed -E 's/^(--body-file|-F)[ =]//')
    body=$cmd
    [ -n "$body_file" ] && [ -r "$body_file" ] && body="$body
$(cat "$body_file")"
    if [ "$verb" = "create" ] || printf '%s' "$bare" | rg -q -- '(^|\s)(--body|-b|--body-file|-F)([ =]|$)' 2>/dev/null; then writes_body=1; fi

    # The files the pull request changes. `gh pr edit 12` names its own pull request, so ask
    # GitHub about that one; otherwise the checked-out branch against its base is the answer.
    explicit=$(printf '%s' "$bare" | rg -o 'pr\s+edit\s+(https://\S+/pull/[0-9]+|[0-9]+)\b' 2>/dev/null | head -1 | awk '{print $3}')
    if [ -n "$explicit" ]; then
      files=$(gh_run pr diff "$explicit" --name-only)
    else
      base=$(printf '%s' "$cmd" | rg -o -- '(--base|-B)[ =]\S+' 2>/dev/null | head -1 | sed -E 's/^(--base|-B)[ =]//')
      # --head and -R name a pull request that need not be this checkout's branch (a worktree
      # branch opened from another folder), so the diff is base...head, not base...HEAD.
      head_opt=$(printf '%s' "$cmd" | rg -o -- '(--head|-H)[ =]\S+' 2>/dev/null | head -1 | sed -E 's/^(--head|-H)[ =]//')
      head_opt=${head_opt#*:}
      repo_opt=$(printf '%s' "$cmd" | rg -o -- '(--repo|-R)[ =]\S+' 2>/dev/null | head -1 | sed -E 's/^(--repo|-R)[ =]//')
      here=1
      if [ -n "$repo_opt" ] && git -C "$cwd" remote -v 2>/dev/null | rg -q 'github\.com' \
         && ! git -C "$cwd" remote -v 2>/dev/null | rg -qi -- "[:/]${repo_opt}(\.git)?\s"; then here=0; fi
      ref="" tip=""
      if [ "$here" = 1 ]; then
        for cand in ${base:+"origin/$base"} ${base:+"$base"} "origin/HEAD" "origin/main" "origin/master" "main" "master"; do
          if git -C "$cwd" rev-parse --verify --quiet "$cand" >/dev/null 2>&1; then ref=$cand; break; fi
        done
        for cand in ${head_opt:+"origin/$head_opt"} ${head_opt:+"$head_opt"}; do
          if git -C "$cwd" rev-parse --verify --quiet "$cand" >/dev/null 2>&1; then tip=$cand; break; fi
        done
        [ -z "$head_opt" ] && tip=HEAD
      fi
      if [ -n "$ref" ] && [ -n "$tip" ]; then
        files=$(git -C "$cwd" diff --name-only "$ref"..."$tip" 2>/dev/null)
      elif [ -n "$head_opt" ]; then
        slug=${repo_opt:-$(gh_run repo view --json nameWithOwner --jq .nameWithOwner)}
        [ -n "$base" ] || base=$(gh_run api "repos/$slug" --jq .default_branch)
        [ -n "$slug" ] && [ -n "$base" ] || exit 0
        files=$(gh_run api "repos/$slug/compare/$base...$head_opt" --jq '.files[].filename')
      else
        exit 0
      fi
    fi
    branch=${head_opt:-$(git -C "$cwd" rev-parse --abbrev-ref HEAD 2>/dev/null)}
    ;;
  mcp__github__create_pull_request|mcp__github__update_pull_request)
    mowner=$(printf '%s' "$input" | jq -r '.tool_input.owner // empty' 2>/dev/null)
    mrepo=$(printf '%s' "$input" | jq -r '.tool_input.repo // empty' 2>/dev/null)
    [ -n "$mowner" ] && [ -n "$mrepo" ] || exit 0
    slug="$mowner/$mrepo"
    body=$(printf '%s' "$input" | jq -r '.tool_input.body // empty' 2>/dev/null)
    num=$(printf '%s' "$input" | jq -r '.tool_input.pull_number // .tool_input.pullNumber // .tool_input.number // empty' 2>/dev/null)
    branch=$(printf '%s' "$input" | jq -r '.tool_input.head // empty' 2>/dev/null)
    branch=${branch#*:}
    if [ -n "$num" ]; then
      verb=edit; explicit=$num
      [ "$(printf '%s' "$input" | jq -r '.tool_input | has("body")' 2>/dev/null)" = "true" ] && writes_body=1
      files=$(gh_run pr diff "$num" -R "$slug" --name-only)
    else
      verb=create; writes_body=1
      mbase=$(printf '%s' "$input" | jq -r '.tool_input.base // empty' 2>/dev/null)
      [ -n "$mbase" ] && [ -n "$branch" ] || exit 0
      # The checkout in the session's directory answers when it is this repository; else ask GitHub.
      if git -C "$cwd" remote -v 2>/dev/null | rg -qi -- "[:/]${slug}(\.git)?\s"; then
        ref=""
        for cand in "origin/$mbase" "$mbase"; do
          if git -C "$cwd" rev-parse --verify --quiet "$cand" >/dev/null 2>&1; then ref=$cand; break; fi
        done
        tip=""
        for cand in "$branch" "origin/$branch" "HEAD"; do
          if git -C "$cwd" rev-parse --verify --quiet "$cand" >/dev/null 2>&1; then tip=$cand; break; fi
        done
        [ -n "$ref" ] && [ -n "$tip" ] && files=$(git -C "$cwd" diff --name-only "$ref"..."$tip" 2>/dev/null)
      else
        files=$(gh_run api "repos/$slug/compare/$mbase...$branch" --jq '.files[].filename')
      fi
    fi
    ;;
  *) exit 0 ;;
esac
[ -n "$files" ] || exit 0
printf '%s\n' "$files" | touches_ui || exit 0

where="${slug:-$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null)}|$branch|$explicit"
format="One image goes under a Screenshots heading with a one-line caption. Two to $MAX_IMAGES go in a table, one labelled row per screen or state, with Before and After columns only when the screen existed before. Crop each to the part that changed (the card, the row, the dialog), not the full page, unless the layout itself changed. Host with clanky-host FILE, which prints the markdown; do not commit images to the repo. Guide: $GUIDE"

if printf '%s' "$body" | carries_image; then
  n=$(printf '%s' "$body" | count_images)
  [ "${n:-0}" -gt "$MAX_IMAGES" ] && remind "many|$where" "This description carries $n images; the limit a reviewer will read is $MAX_IMAGES. Keep the ones that show a different screen or state, crop each to the changed area, and move the rest into a closed <details> block or drop them. Guide: $GUIDE"
  exit 0
fi
printf '%s' "$body" | carries_waiver && exit 0

if [ -z "$writes_body" ]; then
  # An edit that leaves the body alone: speak only if the description there is bare too.
  current=$(gh_run pr view ${explicit:+"$explicit"} ${slug:+-R "$slug"} --json body --jq .body)
  printf '%s' "$current" | carries_image && exit 0
  printf '%s' "$current" | carries_waiver && exit 0
  remind "bare|$where" "This pull request changes UI files and its description has no screenshot. Add them in a follow-up edit of the body, or add the line 'Screenshots: none, <reason>'. $format"
fi

refuse "This pull request changes UI files and its description shows no screenshot. Either add one, or add the line 'Screenshots: none, <reason>' to the body (a refactor with nothing visible changed, a screen that needs production data; 'Screenshots: pending, <what it waits on>' when the image host is down). $format"

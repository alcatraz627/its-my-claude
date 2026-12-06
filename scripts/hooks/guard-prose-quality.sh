#!/bin/bash
# Hard gate: banned prose tells cannot ship into written artifacts. Blocks a
# Write/Edit that puts earnest-prose em-dashes (owner budget: zero), a
# verdict-first opener, or a heavily slop-scored body into a prose file
# (.md/.html/.txt). Chat replies are the prose-smell Stop hook's surface;
# this guard covers the layer that shipped the 2026-07-28 banner incident
# (atone ai-smell-prose-against-stored-voice): prose written INTO files.
#
# Scoring engine: scripts/style/prose-lint.py (strips code fences, inline
# code, blockquotes, and table rows first: quoted defect examples never
# count). Style-system paths that quote banned material by design are exempt.
# Mute (owner only): touch ~/.claude/.no-prose-quality-gate  ·  migration 0041
set -uo pipefail
[ -f "$HOME/.claude/.no-prose-quality-gate" ] && exit 0

input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
fp=$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
mode=""
case "$fp" in
  *.md|*.html|*.txt) mode="prose" ;;
  # Every runtime that puts words in front of a person: web, native, CLI help and messages.
  *.ts|*.tsx|*.js|*.jsx|*.mjs|*.cjs|*.vue|*.svelte|*.py|*.swift|*.sh|*.bash|*.zsh|*.go|*.rs|*.kt|*.rb) mode="code" ;;
  *.json)
    # Only user-facing-copy JSON is gated; internal configs, catalogs, and
    # caches carry conventions of their own (mcp-catalog's dashes, report data).
    case "$fp" in
      *decision-page*|*/decision-pages/*|*locale*|*i18n*|*/lang/*|*strings.json|*copy.json) mode="code" ;;
      *) exit 0 ;;
    esac ;;
  *) exit 0 ;;
esac
case "$fp" in
  # A page under docs/ about testing is still a doc a person reads (docs/tech/testing/,
  # a test-set guide), so only fixtures and mocks inside docs/ are skipped.
  */docs/*fixture*|*/docs/*mock*) exit 0 ;;
  */docs/*) ;;
  *test*|*spec*|*__tests__*|*fixture*|*mock*|*probe*|*/hooks/replay/*) exit 0 ;;
  # A checkpoint is an agent-facing record with its own parse contract: the
  # mini dump REQUIRES "**Done:**", which this gate read as a verdict-first
  # opener, so a valid mini could not be written (sys-monitor, 2026-09-08).
  */_*.claude.md|_*.claude.md) exit 0 ;;
esac
case "$fp" in
  */style/*|*/atone/*|*/i-dream/*|*/sweep/*|*language-quality*|*/ste-writing/*|*/node_modules/*|*/derived/*|*thesaurus*) exit 0 ;;
esac

sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
# Heed tracking: a block on a file is heeded when the next write to that file is
# clean (hook_heed_note in hook-common.sh).
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null || true
heed() { type hook_heed_note >/dev/null 2>&1 && hook_heed_note guard-prose-quality "$sid" "$fp" "$1"; return 0; }
blocked() { heed fired; bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-prose-quality --action block --heeded unknown --target "$fp" >/dev/null 2>&1 || true; }

content=$(printf '%s' "$input" | jq -r '.tool_input.content // .tool_input.new_string // empty' 2>/dev/null)
[ -n "$content" ] || { heed clean; exit 0; }

# Lint only ADDED lines (D9, 2026-08-14). Carried context kept re-triggering
# the gate on pre-existing dashes the edit never touched: old_string text
# rides into new_string on an Edit, and a Write over an existing file
# re-emits every line the file already had. Subtract the old line-set; a
# line that already existed anywhere in the old text is not new prose.
old=$(printf '%s' "$input" | jq -r '.tool_input.old_string // empty' 2>/dev/null)
if [ -z "$old" ] && [ -f "$fp" ]; then
  old=$(cat "$fp" 2>/dev/null)
fi
if [ -n "$old" ]; then
  content=$(OLD="$old" NEW="$content" python3 -c '
import os
old = set(os.environ.get("OLD", "").splitlines())
new = os.environ.get("NEW", "").splitlines()
print("\n".join(l for l in new if l not in old))' 2>/dev/null)
  [ -n "$content" ] || { heed clean; exit 0; }
fi

# An .html file is often an application, not a document. Its <style> and
# <script> bodies are code and score as gibberish prose (a CSS token block
# measured 14.95 against a block line of 8). Judge only the markup's text.
if [ "$mode" = "prose" ]; then
  case "$fp" in
    *.html)
      content=$(printf '%s' "$content" | python3 -c 'import re,sys
s=sys.stdin.read()
s=re.sub(r"(?is)<style\b.*?(</style>|\Z)"," ",s)
s=re.sub(r"(?is)<script\b.*?(</script>|\Z)"," ",s)
# An Edit payload is a bare fragment, so tag-stripping alone misses it. Drop
# lines whose shape is code: braces, arrows, var(), a selector head, or a
# declaration. A bare semicolon is NOT a marker; house prose is full of them.
# A statement ending in a semicolon AND carrying an assignment or a call is
# code though, which is what a braceless JS line looks like. Comments stay:
# they carry no terminator, so they still reach the linter as the prose they are.
CODE = re.compile(r"[{}]|=>|var\(--|^\s*[.#@][\w-]+[\s,{]|^\s*:root|[\w-]+\s*:\s*\S+;|[=(].*;\s*$")
# A dash is the owner zero-budget tell, and a UI string carrying one IS prose,
# so no shape rule may strip that line. Without this, prose ending in ";"
# escapes scoring entirely.
KEEP = re.compile(r"[–\u2014]")
sys.stdout.write("\n".join(l for l in s.split("\n") if KEEP.search(l) or not CODE.search(l)))' 2>/dev/null)
      # A pure code/markup edit leaves no prose worth judging.
      words=$(printf '%s' "$content" | tr -cs "[:alpha:]" " " | wc -w | tr -d " ")
      [ "${words:-0}" -ge 25 ] 2>/dev/null || { heed clean; exit 0; }
      ;;
  esac
fi

if [ "$mode" = "code" ]; then
  findings=$(printf '%s' "$content" | python3 "$HOME/.claude/scripts/style/code-copy-lint.py" --json --path "$fp" - 2>/dev/null | jq -r '.findings[:3] | map("  [" + (.tells|join("|")) + "] " + .text) | join("\n")' 2>/dev/null)
  if [ -n "$findings" ]; then
    blocked
    jq -n --arg r "COPY BLOCKED for $fp: user-facing strings carry banned language tells:
$findings
Rules: conventions/language-quality.md, section UI copy. A state is shown as a word, chip, dot or number, not a sentence that narrates it. No casual idiom, no machine tokens, no connective dashes. Reword to the plain state and retry. Comments are not counted." '{decision:"block", reason:$r}'
  else
    heed clean
  fi
  exit 0
fi

# The prose engine decides which tells block on a document (style/profiles.json,
# surface "doc"); this gate keeps the added-lines filter, the mute and the message.
report=$(printf '%s' "$content" | python3 "$HOME/.claude/scripts/style/prose-lint.py" --profile doc - 2>/dev/null) || exit 0
nblock() { printf '%s' "$report" | jq -r --arg t "$1" '[.findings[]? | select(.tell==$t and .action=="block")] | length' 2>/dev/null; }
dashes=$(nblock em-dash)
verdict=$(nblock verdict-opener)
over=$(nblock lint-score-block)
score=$(printf '%s' "$report" | jq -r '.score // 0' 2>/dev/null)
limit=$(printf '%s' "$report" | jq -r '[.findings[]? | select(.tell=="lint-score-block") | .text][0] // 8' 2>/dev/null)

fail=""
[ "${dashes:-0}" -gt 0 ] 2>/dev/null && fail="$fail ${dashes} connective em/en-dash(es) in earnest prose (owner budget: zero; quotes/code/tables are already excluded)."
[ "${verdict:-0}" -gt 0 ] 2>/dev/null && fail="$fail Verdict-first opener (facts before conclusions; the done-verdict is the owner's)."
[ "${over:-0}" -gt 0 ] 2>/dev/null && fail="$fail prose-lint score ${score}/100w (block line: ${limit})."

if [ -n "$fail" ]; then
  blocked
  spans=$(printf '%s' "$report" | jq -r '[.findings[]? | select((.tell=="em-dash" or .tell=="verdict-opener") and .action=="block") | .snippet] | .[:3] | map("  > " + .) | join("\n")' 2>/dev/null)
  jq -n --arg r "PROSE BLOCKED for $fp:$fail
$spans
Rewrite per conventions/language-quality.md (short sentences, no two-split chains, facts first), then retry. Check any draft: python3 ~/.claude/scripts/style/prose-lint.py" '{decision:"block", reason:$r}'
  exit 0
fi
heed clean
exit 0

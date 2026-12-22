#!/usr/bin/env bash
# wizard.sh: answer a decision page in the terminal instead of the browser.
#
# Same page, same config.json, same answer string, same POST endpoint the
# browser's Submit button uses. The only difference is the surface: this one
# stays inside the terminal, which matters for a session running fullscreen
# where opening a browser is a context switch.
#
# It is deliberately NOT a second source of truth. It collects the picks, then
# `decision-page.sh compose` writes the answer string and `decision-page.sh
# submit` sends it, the same composer and submit path every surface uses. A page
# answered here and a page answered in the browser are indistinguishable.
#
# usage: wizard.sh <slug> [--dry-run]
#          --dry-run   compose and print the answer string, submit nothing
set -uo pipefail

TUI="$HOME/.claude/scripts/tui"
# shellcheck source=/dev/null
. "$TUI/colors.sh"; . "$TUI/tty.sh"; . "$TUI/require.sh"; . "$TUI/pick.sh"
tui_colors_init

SLUG="${1:-}"; shift 2>/dev/null || true
DRY=0; PREVIEW=0
for a in "$@"; do
  [ "$a" = "--dry-run" ] && DRY=1
  [ "$a" = "--preview" ] && PREVIEW=1
done
[ -n "$SLUG" ] || { echo "usage: wizard.sh <slug> [--dry-run]" >&2; exit 2; }

# Real separator BYTES. Every downstream tool here (tr, awk) is the BSD build,
# which does not read \xNN escapes and would otherwise translate the literal
# characters instead, silently eating every "e" in a label.
US=$'\x1f'   # between fields of one option
RS=$'\x1e'   # between options
# Between the fields of a row. Not a tab: tab is whitespace to `read`, which
# collapses empty fields, so a page with no group shifted every field left.
FS=$'\x1d'
REG="$HOME/.claude/assets/decision-pages"
DP="$(dirname "$0")/decision-page.sh"
PAGE="$REG/$SLUG"
CFG="$PAGE/config.json"
[ -f "$CFG" ] || { echo "wizard: no page '$SLUG' (looked for $CFG)" >&2; exit 2; }

# One python pass produces everything the shell loop needs, tab-delimited, so the
# shell never parses JSON. Fields: id, group, question, context, then the options
# as code\x1flabel\x1frec triples joined by \x1e.
rows=$(python3 - "$CFG" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))
groups = cfg.get("groups") or {}
for d in cfg.get("decisions") or []:
    opts = []
    for o in d.get("options") or []:
        opts.append("\x1f".join([o.get("code",""), o.get("label",""), "1" if o.get("rec") else "0"]))
    print("\x1d".join([
        d.get("id",""),
        d.get("group",""),
        (groups.get(d.get("group",""), {}) or {}).get("context",""),
        d.get("question",""),
        d.get("context",""),
        "\x1e".join(opts),
    ]))
PY
) || { echo "wizard: could not read $CFG" >&2; exit 2; }

[ -n "$rows" ] || { echo "wizard: page '$SLUG' has no decisions" >&2; exit 2; }
total=$(printf '%s\n' "$rows" | wc -l | tr -d ' ')
title=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("title") or "")' "$CFG")

W=$(( ${COLUMNS:-100} > 100 ? 96 : ${COLUMNS:-100} - 4 ))
wrap() {  # wrap <indent> <text>   (always ends with a newline)
  local ind="$1"; shift
  printf '%s\n' "$*" | fold -s -w "$(( W > 20 ? W : 76 ))" | sed "s/^/$ind/"
}
fit() {   # fit <width> <text>: one line, ellipsis when it will not fit
  local w="$1"; shift
  local t="$*"
  if [ "${#t}" -le "$w" ]; then printf '%s' "$t"
  else printf '%s…' "${t:0:$((w-1))}"; fi
}

if [ "$PREVIEW" = 1 ]; then
  # Show every frame the interactive walk would draw, without prompting for any
  # of them. This exists because "run this command" is not the same as showing
  # someone the thing: the owner asked twice before I understood that.
  printf '\n%s\n' "$title"
  printf 'Enter takes the recommendation. Esc on any row keeps it too.\n'
  n=0; lastg=""
  while IFS="$FS" read -r id group gctx question qctx optblob; do
    n=$((n+1))
    if [ "$group" != "$lastg" ] && [ -n "$group" ]; then
      printf '\n── %s ──\n' "$group"
      [ -n "$gctx" ] && wrap "  " "$gctx"
      lastg="$group"
    fi
    printf '\n[%d/%d] %s\n' "$n" "$total" "$question"
    [ -n "$qctx" ] && wrap "      " "$qctx"
    while IFS= read -r opt; do
      [ -n "$opt" ] || continue
      ocode=${opt%%"$US"*}; rest=${opt#*"$US"}
      olabel=${rest%%"$US"*}; orec=${rest##*"$US"}
      mark=''; [ "$orec" = "1" ] && mark='  ‹recommended›'
      printf '      %s) %s%s\n' "$ocode" "$(fit $(( W - 22 )) "$olabel")" "$mark"
    done <<< "$(printf '%s' "$optblob" | tr "$RS" '\n')"
    printf '      %s> ▏\n' "$id"
  done <<< "$rows"
  printf '\n      add a note on <id>? [y/N]      (asked once per row, opt-in)\n'
  printf '      anything the form could not hold? [y/N]\n'
  printf '\n── the answer ──\n%s\n' "$(bash "$DP" compose "$SLUG" </dev/null)"
  printf '\n      send this to the session? [y/N]\n'
  exit 0
fi

if ! tui_have_tty; then
  # Headless is not a failure, it is the all-recommended answer. Print it rather
  # than hanging on a picker nobody can see.
  echo "wizard: no tty; composing the all-recommended answer without prompting" >&2
  bash "$DP" compose "$SLUG" </dev/null
  exit $?
fi

printf '\n%s%s%s\n' "${TUI_BOLD:-}" "$title" "${TUI_RESET:-}"
printf '%sEnter takes my recommendation. Esc on any row keeps it too.%s\n' "${TUI_DIM:-}" "${TUI_RESET:-}"

picks_tsv=""; notes_tsv=""; i=0; lastgroup=""
while IFS="$FS" read -r id group gctx question qctx optblob; do
  i=$((i+1))
  if [ "$group" != "$lastgroup" ] && [ -n "$group" ]; then
    printf '\n%s── %s ──%s\n' "${TUI_CYAN:-}" "$group" "${TUI_RESET:-}"
    [ -n "$gctx" ] && wrap "  ${TUI_DIM:-}" "$gctx" && printf '%s' "${TUI_RESET:-}"
    lastgroup="$group"
  fi
  printf '\n%s[%d/%d] %s%s\n' "${TUI_BOLD:-}" "$i" "$total" "$question" "${TUI_RESET:-}"
  [ -n "$qctx" ] && { wrap "      ${TUI_DIM:-}" "$qctx"; printf '%s' "${TUI_RESET:-}"; }

  # code<TAB>label for tui_pick_key; the recommended row is sorted first and marked
  # before its label, so a long label is what gets cut, never the marker
  menu=$(printf '%s' "$optblob" | tr "$RS" '\n' | awk -F"$US" -v R="${TUI_GREEN:-}" -v Z="${TUI_RESET:-}" '
    { if ($3=="1") rec = $1 "\t" R "(recommended)" Z " " $2; else rest = rest $1 "\t" $2 "\n" }
    END { if (rec) print rec; printf "%s", rest }')
  pick=$(printf '%s\n' "$menu" | tui_pick_key --prompt "$id> " --non-tty first 2>/dev/null || true)
  if [ -z "$pick" ]; then
    pick=$(printf '%s' "$optblob" | tr "$RS" '\n' | awk -F"$US" '$3=="1"{print $1; exit}')
    printf '      %skept the recommendation: %s%s\n' "${TUI_DIM:-}" "$pick" "${TUI_RESET:-}"
  fi
  picks_tsv="$picks_tsv$id	$pick
"

  # a note is opt-in per row, never a required field
  if tui_confirm "      add a note on $id?" 2>/dev/null; then
    n=''; tui_read_tty -p "      $id note: " n || n=''
    [ -n "$n" ] && notes_tsv="$notes_tsv$id	$n
"
  fi
done <<< "$rows"

end=''
if tui_confirm $'\nanything the form could not hold?' 2>/dev/null; then
  tui_read_tty -p "notes: " end || end=''
fi

answer=$(python3 -c '
import json, sys
pairs = lambda s: dict(l.split("\t", 1) for l in s.splitlines() if "\t" in l)
print(json.dumps({"d": pairs(sys.argv[1]), "dnotes": pairs(sys.argv[2]), "endnotes": sys.argv[3]}))
' "$picks_tsv" "$notes_tsv" "$end" | bash "$DP" compose "$SLUG") || { echo "wizard: could not compose the answer" >&2; exit 1; }

printf '\n%s── the answer ──%s\n%s\n\n' "${TUI_CYAN:-}" "${TUI_RESET:-}" "$answer"

if [ "$DRY" = 1 ]; then
  echo "(dry run: nothing submitted)"
  exit 0
fi
if ! tui_confirm "send this to the session?" yes; then
  echo "not sent. Re-run when ready, or answer it in bfb: file://$HOME/.claude/assets/decision-pages/$SLUG/"
  exit 1
fi

printf '%s' "$answer" | bash "$DP" submit "$SLUG" --via wizard >/dev/null
case $? in
  0) printf '%ssent.%s The session picks it up the same way it would a browser Submit.\n' "${TUI_GREEN:-}" "${TUI_RESET:-}" ;;
  3) printf '%sthis page is already answered.%s Answer it in bfb to replace the ruling: file://'"$HOME"'/.claude/assets/decision-pages/%s/\n' \
       "${TUI_YELLOW:-}" "${TUI_RESET:-}" "$SLUG"; exit 1 ;;
  *) printf '%scould not send it.%s Nothing was written. Paste this into the chat instead:\n\n%s\n' \
       "${TUI_YELLOW:-}" "${TUI_RESET:-}" "$answer"; exit 1 ;;
esac

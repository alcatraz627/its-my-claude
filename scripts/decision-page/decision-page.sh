#!/bin/bash
# decision-page.sh: interactive decision/feedback pages for a human, driven by agents.
#
# An agent that needs structured human feedback on many items (design reviews,
# migration plans, per-screen verdicts) creates a page instead of asking N
# questions: every item pre-answered with a recommendation, the human flips
# what's wrong and pastes ONE compact answer string back into chat.
#
# Registry: ~/.claude/assets/decision-pages/<slug>/ (config.json + any images).
# Served by the KANBAN server (:5106) since 2026-08-25: every page renders at
# /dp/<slug>/ from ONE dynamic template, and the kanban Decisions view is the
# hub. Pages are temporary: prune freely. (The old :5197 server is retired.)
#
# Agent contract: `new` scaffolds and prints the TODO; `check <slug>` is the one
# verification call (config parses, schema sane, images exist, page renders) and
# every failure proposes its fix. Never hand a human an unchecked page.
#
# Config schema + answer-string shape: ~/.claude/features/decision-pages.md

set -uo pipefail
# bfb's native host spawns this with an almost empty environment; with HOME
# unset, bash still resolves ~ from the account record.
[ -n "${HOME:-}" ] || HOME=$(cd ~ 2>/dev/null && pwd)
export HOME
HERE="$(cd "$(dirname "$0")" && pwd)"
REG="$HOME/.claude/assets/decision-pages"
PEND="$REG/.pending.txt"          # one slug per line = "handed off, awaiting the human"
# Served by the KANBAN server since 2026-08-25 (DECISION-PAGES-ADOPTION.md):
# one dynamic charter template at /dp/<slug>/, submit at /api/dp-submit/<slug>.
# The old :5197 python server is retired; pages, pending and answers are the
# same files they always were.
PORT=5106
NAME="kanban"
BASE="http://localhost:$PORT/dp"
# The http route draws bfb's components and is for the phone over the tailnet.
VIEW=""
HUB="http://localhost:$PORT/?view=decisions"
# The address handed to the owner: the page's own folder, which the bfb
# extension opens with its full shell (sidebar, tabs, Decisions lens).
bfb_url() { printf 'file://%s/%s/' "$REG" "$1"; }

# TTY-gated palette (std::claude::tui): vars are empty when piped, so callsites never branch.
if [ -f "$HOME/.claude/scripts/tui/colors.sh" ]; then
  # shellcheck source=/dev/null
  . "$HOME/.claude/scripts/tui/colors.sh" && tui_colors_init
else
  B=''; Y=''; C=''; D=''; R=''; G=''; RED=''
fi

die() { printf '%serror:%s %s\n' "$RED" "$R" "$1" >&2; [ -n "${2:-}" ] && printf '%sfix:%s   %s\n' "$Y" "$R" "$2" >&2; exit 1; }

# ── manifest + hub ──────────────────────────────────────────────────────────
# pages.json is what the hub renders; regenerated on every mutating op so the
# hub is never stale. Atomic write (tmp+mv): the server may be reading it.
regen_manifest() {
  mkdir -p "$REG"
  python3 - "$REG" <<'PY'
import json, os, sys, time
reg = sys.argv[1]
pages = []
for slug in sorted(os.listdir(reg)):
    d = os.path.join(reg, slug)
    cfg = os.path.join(d, "config.json")
    if not os.path.isdir(d) or not os.path.exists(cfg): continue
    entry = {"slug": slug, "title": slug, "storageKey": slug,
             "decisions": 0, "sections": 0, "mtime": int(os.path.getmtime(cfg))}
    try:
        c = json.load(open(cfg))
        entry["title"] = c.get("title") or slug
        entry["storageKey"] = c.get("storageKey") or c.get("title") or "default"
        entry["decisions"] = len(c.get("decisions") or [])
        entry["sections"] = len(c.get("sections") or [])
        entry["copyHeader"] = c.get("copyHeader") or ""
    except Exception as e:
        entry["broken"] = str(e)
    pages.append(entry)
tmp = os.path.join(reg, ".pages.json.tmp")
json.dump({"generated": int(time.time()), "pages": pages}, open(tmp, "w"), indent=1)
os.replace(tmp, os.path.join(reg, "pages.json"))
print(f"manifest: {len(pages)} page(s)")
PY
  # the old hub is retired; the kanban Decisions view is the hub now
}

ensure_server() {
  mkdir -p "$REG"
  # The kanban server owns the pages now. If it is down, revive it through
  # svc.sh (idle bookkeeping) with pm2 as the fallback; the port is the truth.
  if lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
    printf 'server: up: %s%s/%s\n' "$C" "$BASE" "$R"; return
  fi
  bash "$HOME/.claude/scripts/dev-servers/svc.sh" up "$NAME" >/dev/null 2>&1 \
    || pm2 restart "$NAME" >/dev/null 2>&1
  local i
  for i in 1 2 3 4 5; do
    lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1 \
      && { printf 'server: revived: %s%s/%s\n' "$C" "$BASE" "$R"; return; }
    sleep 1
  done
  die "kanban server (port $PORT) never came up" "pm2 logs $NAME --lines 20   # why it dies"
}

age_of() { # humanize mtime of a path
  python3 - "$1" <<'PY'
import os, sys, time
s = int(time.time() - os.path.getmtime(sys.argv[1]))
for div, unit in ((86400, "d"), (3600, "h"), (60, "m")):
    if s >= div: print(f"{s//div}{unit}"); break
else: print(f"{s}s")
PY
}

# The board this directory belongs to, or empty. Most pages are made while
# standing somewhere inside the project they are about, which is usually BELOW
# the board's root rather than at it, so the deepest containing root wins.
board_here() {
  python3 - "$PWD" <<'PY' 2>/dev/null || true
import json, os, sys
try:
    reg = json.load(open(os.path.expanduser("~/.claude/kanban/registry.json")))
except Exception:
    sys.exit(0)
cwd = os.path.realpath(sys.argv[1])
best, best_len = "", -1
for slug, b in (reg.get("boards") or {}).items():
    root = b.get("root")
    if not root:
        continue
    root = os.path.realpath(os.path.expanduser(root))
    if (cwd == root or cwd.startswith(root + os.sep)) and len(root) > best_len:
        best, best_len = slug, len(root)
if best:
    print(best)
PY
}

# ── commands ────────────────────────────────────────────────────────────────
cmd_new() {
  local slug="${1:-}"; shift || true
  local title="" topic="" sess="" board="" card="" goal="" milestone="" row=""
  while [ $# -gt 0 ]; do case "$1" in
    --title)   title="${2:?--title needs a value}"; shift 2 ;;
    --topic)   topic="${2:?--topic needs a value}"; shift 2 ;;
    --session) sess="${2:?--session needs a value}"; shift 2 ;;
    # What this page BELONGS to, so an answer can be read back where the work
    # lives (owner, 2026-08-25). --board defaults to the board whose root is
    # this directory; the rest have no way to be guessed.
    --board)   board="${2:?--board needs a value}"; shift 2 ;;
    --card)    card="${2:?--card needs a value}"; shift 2 ;;
    --goal)    goal="${2:?--goal needs a value}"; shift 2 ;;
    --row)     row="${2:?--row needs a goal row number}"; shift 2 ;;
    --milestone) milestone="${2:?--milestone needs a value}"; shift 2 ;;
    *) die "unknown flag for new: $1" "decision-page.sh new <slug> [--title \"…\"] [--topic \"…\"] [--session <id>] [--board <slug>] [--card <id>] [--goal \"…\"] [--row <n>] [--milestone \"…\"]" ;;
  esac; done
  [ -n "$slug" ] || die "new needs a slug" "decision-page.sh new <slug> [--title \"…\"]"
  printf '%s' "$slug" | grep -qE '^[a-z0-9][a-z0-9._-]*$' \
    || die "bad slug '$slug' (lowercase kebab: a-z 0-9 . _ -)" "try: $(printf '%s' "$slug" | tr '[:upper:] ' '[:lower:]-' | tr -cd 'a-z0-9._-')"
  local dir="$REG/$slug"
  if [ -e "$dir" ]; then
    die "page '$slug' already exists ($(age_of "$dir") old)" \
        "inspect: decision-page.sh check $slug · open: decision-page.sh open $slug · replace: decision-page.sh rm $slug first"
  fi
  mkdir -p "$dir"
  # no index.html copy: the kanban server renders every page from config.json
  # with ONE template, so a template fix reaches every page ever made
  # NB: no ${title:-…} here: bash honors quotes INSIDE ${…} even under double
  # quotes, so an apostrophe in the default text breaks the parse of the file.
  [ -n "$title" ] || title="TITLE: every answer drafted; flip what needs changing"
  # the board whose root IS this directory, so the common case needs no flag
  [ -n "$board" ] || board="$(board_here)"
  T="$title" SLUG="$slug" TOPIC="$topic" SESS="${sess:-${CLAUDE_SESSION_ID:-}}" \
  PROJ="${PWD/#$HOME/~}" CREATED="$(date +%Y-%m-%d)" \
  BOARD="$board" CARD="$card" GOAL="$goal" ROW="$row" MILESTONE="$milestone" \
  python3 - "$dir/config.json" <<'PY'
import json, os, sys
# origin: what this page came out of and what it belongs to. Shown on the page,
# and carried by /api/surfaces so the hub can link the answer back to the work.
origin = {k: v for k, v in {
  "session": os.environ.get("SESS", ""), "project": os.environ.get("PROJ", ""),
  "topic": os.environ.get("TOPIC", ""), "created": os.environ.get("CREATED", ""),
  "board": os.environ.get("BOARD", ""), "card": os.environ.get("CARD", ""),
  "goal": os.environ.get("GOAL", ""), "row": os.environ.get("ROW", ""), "milestone": os.environ.get("MILESTONE", ""),
}.items() if v}
cfg = {
  "title": os.environ["T"], "storageKey": os.environ["SLUG"],
  "copyHeader": "feedback", "intro": "Everything is pre-answered with a recommendation. Untouched = agreed.",
}
if origin: cfg["origin"] = origin
cfg["decisions"] = [
    {"id": "D1", "question": "The big call?", "context": "why it matters",
     "options": [{"code": "a", "label": "recommended option", "rec": True},
                  {"code": "b", "label": "alternative"}]}]
cfg["sections"] = [
    {"id": "item-01", "group": "Group A", "title": "First item", "prio": "MUST",
     "read": "my read of it", "images": [],
     "slots": {"KEEP": "…", "CHANGE": "…"}}]
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PY
  ensure_server; regen_manifest
  cat <<EOT

scaffolded: $dir
${B}agent TODO:${R}
  1. Write the real $dir/config.json  (schema: features/decision-pages.md)
  2. Drop referenced images into $dir/
  3. ${B}Verify:${R} decision-page.sh check $slug     ${D}(one call: schema + images + render)${R}
  4. Hand the human the bfb page: ${C}$(bfb_url "$slug")${R}   ${D}(phone or tailnet only: $BASE/$slug/)${R}
EOT
}

cmd_check() {
  local slug="${1:?usage: decision-page.sh check <slug>}"
  local dir="$REG/$slug"
  [ -d "$dir" ] || die "no page '$slug'" "existing pages: $(ls "$REG" 2>/dev/null | rg -v '^(index.html|pages.json)$' | tr '\n' ' '): or scaffold: decision-page.sh new $slug"
  local fails=0
  # 1. config parses + schema-lite, with fix-proposing messages
  python3 - "$dir/config.json" <<'PY' || fails=1
import json, os, re, sys
p = sys.argv[1]
try:
    c = json.load(open(p))
except Exception as e:
    print(f"FAIL config.json does not parse: {e}")
    print(f"  fix: edit {p}: check trailing commas / quotes near the position above")
    sys.exit(1)
probs = []
if not c.get("title"): probs.append("missing 'title'")
if not (c.get("decisions") or c.get("sections")): probs.append("needs at least one of 'decisions' / 'sections'")
if "notes" in c and not isinstance(c["notes"], bool):
    probs.append("'notes' must be true/false (omit for the default: notes available on-demand)")
if "accent" in c and not isinstance(c["accent"], str):
    probs.append("'accent' must be a CSS color string, e.g. \"#7c3aed\"")
if "origin" in c and not isinstance(c["origin"], dict):
    probs.append("'origin' must be an object {session,project,topic,created,board,card,goal,row,milestone}")
elif isinstance(c.get("origin"), dict):
    known = {"session", "project", "topic", "created", "board", "card", "goal", "row", "milestone"}
    for k in sorted(set(c["origin"]) - known):
        probs.append(f"origin.{k} is not a known key; drop it or use one of {sorted(known)}")
    for k in ("board", "card", "goal", "row", "milestone", "session", "topic"):
        if k in c["origin"] and not isinstance(c["origin"][k], str):
            probs.append(f"origin.{k} must be a string")
    if c["origin"].get("row") and not re.fullmatch(r"[0-9a-f]{12}", str(c["origin"].get("goal", ""))):
        probs.append("origin.row without a goal id in origin.goal: the ruling has no goal to land on")
    if c["origin"].get("card") and not c["origin"].get("board"):
        probs.append("origin.card without origin.board: a card id is per board, so the link cannot resolve")
if "groups" in c and not isinstance(c["groups"], dict):
    probs.append("'groups' must be an object of group-name -> {context,color}")
elif isinstance(c.get("groups"), dict):
    # A group key nothing can reach is a SILENT no-op, and that silence is the
    # defect. Sections band by their own `group`, but every decision renders
    # under one fixed group whose metadata is read from groups["Decisions"] and
    # nowhere else. So a page declaring four groups, one per plan, each with its
    # own context, showed exactly one and dropped three without a word.
    # (automation, 2026-08-26, while rewriting 16 decisions for a human who had
    # said they lacked context.)
    reach = set()
    if c.get("decisions"): reach.add("Decisions")
    for sec in c.get("sections") or []:
        reach.add(sec.get("group") or "Items")
    for k in sorted(set(c["groups"]) - reach):
        if c.get("decisions") and not c.get("sections"):
            probs.append(
                f"groups['{k}'] is unreachable: this page has decisions and no sections, "
                f"so the only group key a decision reads is 'Decisions'. Rename it to "
                f"'Decisions', or give the items that belong to it a sections[] entry "
                f"with \"group\": \"{k}\".")
        else:
            probs.append(
                f"groups['{k}'] is unreachable: no section carries \"group\": \"{k}\""
                + (" and decisions only read groups['Decisions']" if c.get("decisions") else "")
                + f". Reachable here: {sorted(reach) or ['(none)']}.")
ids = set()
missing = []
# an images entry is a filename or {src, marks}; the file checks need the filename
src_of = lambda im: im.get("src") if isinstance(im, dict) else im
here = lambda im: isinstance(src_of(im), str) and os.path.exists(os.path.join(os.path.dirname(p), src_of(im)))
for d in c.get("decisions") or []:
    if not d.get("id"): probs.append("a decision has no 'id'"); continue
    if d["id"] in ids: probs.append(f"duplicate id '{d['id']}'")
    ids.add(d["id"])
    if "note" in d and not isinstance(d["note"], str): probs.append(f"{d['id']}: 'note' must be a string")
    recs = [o for o in d.get("options") or [] if o.get("rec")]
    if not d.get("options"): probs.append(f"{d['id']}: no options")
    elif len(recs) != 1: probs.append(f"{d['id']}: needs exactly one option with rec:true (has {len(recs)})")
    # a visual one-of-many: images ride the option, and the page turns the group
    # into a gallery. The built-in reject option is `none: true` on the decision.
    for o in d.get("options") or []:
        if "images" in o and not isinstance(o["images"], list):
            probs.append(f"{d['id']}/{o.get('code','?')}: option 'images' must be a list of filenames")
        for im in o.get("images") or []:
            if not here(im):
                missing.append(f"{d['id']}/{o.get('code','?')}: {src_of(im)}")
    if "images" in d and not isinstance(d["images"], list):
        probs.append(f"{d['id']}: 'images' must be a list of filenames")
    for im in d.get("images") or []:
        if not here(im):
            missing.append(f"{d['id']}: {src_of(im)}")
    if "none" in d and not isinstance(d["none"], bool):
        probs.append(f"{d['id']}: 'none' must be true/false (it adds a built-in \"None of these\" option)")
    if d.get("noneCode") and d["noneCode"] in {o.get("code") for o in d.get("options") or []}:
        probs.append(f"{d['id']}: noneCode '{d['noneCode']}' collides with an authored option code")
# An image entry is a filename, or {src, caption, marks:[{x,y,w,h,label}]} where the
# caption says what the picture shows and the marks are boxes drawn over it to show
# what to look at, x/y/w/h as fractions 0 to 1 of the picture. Returns the src so
# the path rules below apply to it.
def mark_entry(owner, im):
    src = im.get("src")
    if not isinstance(src, str) or not src:
        probs.append(f"{owner}: an image object needs a 'src' filename")
        return None
    if "caption" in im and not isinstance(im["caption"], str):
        probs.append(f"{owner}: {src} caption must be text")
    for k, m in enumerate(im.get("marks") or []):
        bad = [f for f in ("x", "y", "w", "h") if not isinstance(m.get(f) if isinstance(m, dict) else None, (int, float))
               or not 0 <= m[f] <= 1]
        if bad:
            probs.append(f"{owner}: {src} mark {k + 1} needs x, y, w, h as fractions 0 to 1 (bad: {', '.join(bad)})")
        elif m["x"] + m["w"] > 1.0001 or m["y"] + m["h"] > 1.0001:
            probs.append(f"{owner}: {src} mark {k + 1} runs off the picture (x+w and y+h must be 1 or less)")
        if isinstance(m, dict) and "label" in m and not isinstance(m["label"], str):
            probs.append(f"{owner}: {src} mark {k + 1} label must be text")
    if "marks" in im and not isinstance(im["marks"], list):
        probs.append(f"{owner}: {src} 'marks' must be a list")
    return src

# An image must live inside the page's own folder: the page refuses anything
# else, because a file:// page that could reach ../ could read the whole disk.
# An .html entry is fine there and renders as a live preview tile.
def outside(owner, entries):
    for im in entries or []:
        if isinstance(im, dict):
            im = mark_entry(owner, im)
        if not isinstance(im, str): continue
        parts = im.replace("\\", "/").split("/")
        if im.startswith(("/", "~")) or ".." in parts:
            probs.append(f"{owner}: image '{im}' is outside the page folder")
            fixes.add(f"copy the file into {os.path.dirname(p)}/ and list it by its bare name")
fixes = set()
for d in c.get("decisions") or []:
    outside(d.get("id", "?"), d.get("images"))
    for o in d.get("options") or []:
        outside(f"{d.get('id','?')}/{o.get('code','?')}", o.get("images"))
for s in c.get("sections") or []:
    outside(s.get("id", "?"), s.get("images"))
for s in c.get("sections") or []:
    if not s.get("id"): probs.append("a section has no 'id'"); continue
    if s["id"] in ids: probs.append(f"duplicate id '{s['id']}'")
    ids.add(s["id"])
    if "note" in s and not isinstance(s["note"], str): probs.append(f"{s['id']}: 'note' must be a string")
    for im in s.get("images") or []:
        if not here(im): missing.append(f"{s['id']}: {src_of(im)}")
for m in probs: print(f"FAIL schema: {m}")
for f in sorted(fixes): print(f"  fix: {f}")
if missing:
    print("FAIL missing images: " + ", ".join(missing))
    print(f"  fix: drop the files into {os.path.dirname(p)}/ or remove them from 'images'")
if probs or missing: sys.exit(1)
# The page pairs a screen's light and dark pictures by file name and shows one with a
# switch, so a picture whose twin it cannot find is named here. Never a failure.
import re
def words(n): return [w for w in re.split(r"[-_ .]+", os.path.splitext(os.path.basename(n))[0].lower()) if w]
def alone(entries):
    names = [src_of(im) for im in entries or []]
    tone = {n: next((w for w in words(n) if w in ("light", "dark")), "") for n in names}
    rest = {n: [w for w in words(n) if w not in ("light", "dark")] for n in names}
    if {"light", "dark"} <= set(tone.values()):
        return [n for n in names if tone[n] and not any(tone[o] not in ("", tone[n]) and rest[o] == rest[n] for o in names)]
    return []
for d in c.get("decisions") or []:
    for owner, e in [(d["id"], d)] + [(f"{d['id']}/{o.get('code','?')}", o) for o in d.get("options") or []]:
        for n in alone(e.get("images")): print(f"note {owner}: {n} has no light or dark twin; name both <screen>-light and <screen>-dark")
for s in c.get("sections") or []:
    for n in alone(s.get("images")): print(f"note {s['id']}: {n} has no light or dark twin; name both <screen>-light and <screen>-dark")
d, s = len(c.get("decisions") or []), len(c.get("sections") or [])
print(f"ok  config: {d} decision(s), {s} section(s), title: {c['title'][:60]}")
PY
  # 2. serving + rendering
  ensure_server >/dev/null
  local code; code=$(curl -so /dev/null -w '%{http_code}' "$BASE/$slug/" 2>/dev/null || echo 000)
  if [ "$code" = "200" ]; then printf 'ok  renders: %s/%s/ (HTTP 200)\n' "$BASE" "$slug"
  else printf 'FAIL not serving (HTTP %s)\n  fix: decision-page.sh serve   # then re-check\n' "$code"; fails=1; fi
  regen_manifest >/dev/null
  if [ "$fails" = 0 ]; then
    printf '%sREADY%s: hand the human the bfb page: %s%s%s   %s(phone or tailnet only: %s/%s/)%s\n' "$G" "$R" "$C" "$(bfb_url "$slug")" "$R" "$D" "$BASE" "$slug" "$R"
  else
    printf '%sNOT READY%s: fix the FAIL lines above, then: decision-page.sh check %s\n' "$RED" "$R" "$slug"; exit 1
  fi
}

cmd_list() {
  ensure_server >/dev/null; regen_manifest >/dev/null
  local any=0
  for d in "$REG"/*/; do
    [ -d "$d" ] || continue
    local s; s="$(basename "$d")"
    local items; items=$(python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));print(str(len(c.get("decisions") or []))+"d+"+str(len(c.get("sections") or []))+"s")' "$d/config.json" 2>/dev/null || echo "?")
    local title; title=$(python3 -c 'import json,sys;print((json.load(open(sys.argv[1])).get("title") or "")[:48])' "$d/config.json" 2>/dev/null || echo "(broken config)")
    printf '%s%-22s%s %-8s %-5s %s%s/%s/%s  %s%s%s\n' "$B" "$s" "$R" "$items" "$(age_of "$d")" "$C" "$BASE" "$s" "$R" "$D" "$title" "$R"
    any=1
  done
  [ "$any" = 1 ] || printf 'no pages yet: scaffold one: decision-page.sh new <slug>\n'
  printf '%shub:%s %s%s%s\n' "$D" "$R" "$C" "$HUB" "$R"
}

cmd_status() {
  if lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then printf 'server: %sup%s (kanban, port %s)\n' "$G" "$R" "$PORT"
  else printf 'server: %sdown%s: start: decision-page.sh serve\n' "$RED" "$R"; fi
  local n; n=$(ls -d "$REG"/*/ 2>/dev/null | wc -l | tr -d ' ')
  printf 'pages:  %s  ·  hub: %s%s%s\n' "$n" "$C" "$HUB" "$R"
  local pend=0; [ -f "$PEND" ] && pend=$(grep -cv '^[[:space:]]*$' "$PEND" 2>/dev/null); pend=${pend:-0}
  if [ "$pend" -gt 0 ]; then
    printf 'await:  %s%s awaiting an answer%s: %s\n' "$Y" "$pend" "$R" "$(grep -v '^[[:space:]]*$' "$PEND" 2>/dev/null | tr '\n' ' ')"
  fi
}

cmd_prune() {
  local days=""
  while [ $# -gt 0 ]; do case "$1" in
    --older-than) days="${2:?--older-than needs days}"; shift 2 ;;
    *) die "unknown flag for prune: $1" "decision-page.sh prune --older-than <days>" ;;
  esac; done
  [ -n "$days" ] || die "prune needs --older-than <days>" "decision-page.sh prune --older-than 14"
  local victims; victims=$(find "$REG" -mindepth 1 -maxdepth 1 -type d -mtime "+$days" 2>/dev/null)
  [ -n "$victims" ] || { echo "nothing older than ${days}d: registry is clean"; exit 0; }
  printf 'would remove:\n%s\n' "$victims"
  if [ -t 0 ] && [ -f "$HOME/.claude/scripts/tui/pick.sh" ]; then
    . "$HOME/.claude/scripts/tui/pick.sh"
    tui_confirm "trash these $(echo "$victims" | wc -l | tr -d ' ') page(s)?" || { echo "aborted"; exit 1; }
  fi
  echo "$victims" | while IFS= read -r v; do trash "$v" && echo "trashed: $(basename "$v")"; done
  regen_manifest
}

# Move unanswered pages older than N days to Archived. They stay on disk and can
# still be opened and answered; `pending add <slug>` puts one back. Age is the
# config's, the same age the lists show.
cmd_archive() {
  local days="" dry=0
  while [ $# -gt 0 ]; do case "$1" in
    --older-than) days="${2:?--older-than needs days}"; shift 2 ;;
    --dry-run) dry=1; shift ;;
    *) die "unknown flag for archive: $1" "decision-page.sh archive --older-than <days> [--dry-run]" ;;
  esac; done
  [[ "$days" =~ ^[0-9]+$ ]] || die "archive needs --older-than <days>" "decision-page.sh archive --older-than 5"
  local n=0 cfg dir slug
  while IFS= read -r cfg; do
    dir=$(dirname "$cfg"); slug=$(basename "$dir")
    { [ -f "$dir/.answer.json" ] || [ -f "$dir/.cleared" ]; } && continue
    n=$((n+1)); printf '%s\n' "$slug"
    [ "$dry" = 1 ] || cmd_pending clear "$slug" >/dev/null
  done < <(find "$REG" -mindepth 2 -maxdepth 2 -name config.json -mmin "+$((days*1440))" 2>/dev/null)
  if [ "$dry" = 1 ]; then echo "would archive $n page(s)"; return 0; fi
  echo "archived $n page(s)"
  [ -n "${GCC_SCHED_META:-}" ] && printf 'outcome=ok\nreason=done\ndetail=%s\n' "$([ "$n" -gt 0 ] && echo "$n moved to Archived")" > "$GCC_SCHED_META"
  return 0
}

# ── pending ledger ──────────────────────────────────────────────────────────
# "handed off, awaiting the human's answer": the answered/unanswered state
# lives in the human's browser localStorage, which a shell can't read, so the
# agent maintains this ledger explicitly: `pending add <slug>` on handoff,
# `pending clear <slug>` once the answer is pasted back. The statusline reads
# the line count of $PEND directly (no server, no python) to show a waiting chip.
cmd_pending() {
  local sub="${1:-list}"; shift 2>/dev/null || true
  mkdir -p "$REG"; touch "$PEND"
  case "$sub" in
    add)   local slug="${1:?usage: decision-page.sh pending add <slug>}"
           grep -qxF "$slug" "$PEND" || printf '%s\n' "$slug" >> "$PEND"
           rm -f "$REG/$slug/.cleared"
           printf 'pending: %s%s%s: clear once answered: decision-page.sh pending clear %s\n' "$Y" "$slug" "$R" "$slug"
           printf '  ARM THE WAKE IN THIS TURN: run this exact Bash call with run_in_background: true\n'
           printf '    until [ -f "%s/%s/.answer.json" ]; do sleep 5; done; echo "decision page %s answered"\n' "$REG" "$slug" "$slug"
           printf '  (it exits on submit and re-invokes you; the server also ipcs the origin session as backup.\n'
           printf '   an unarmed handoff means next-session pickup: say so to the human if you deliberately defer.)\n' ;;
    clear) local slug="${1:?usage: decision-page.sh pending clear <slug>}"
           local tmp="$PEND.$$.tmp"
           grep -vxF "$slug" "$PEND" > "$tmp" 2>/dev/null; mv -f "$tmp" "$PEND"
           # bfb reads this marker to file the page as handled rather than still waiting.
           [ -d "$REG/$slug" ] && : > "$REG/$slug/.cleared"
           printf 'cleared: %s\n' "$slug" ;;
    list)  grep -v '^[[:space:]]*$' "$PEND" 2>/dev/null || printf 'no pages awaiting an answer\n' ;;
    count) local n; n=$(grep -cv '^[[:space:]]*$' "$PEND" 2>/dev/null); printf '%s\n' "${n:-0}" ;;
    *)     die "unknown pending subcommand: $sub" "decision-page.sh pending add|clear|list|count [slug]" ;;
  esac
}

# ── band (what the gcc-mods bar and statusline chip leave out) ───────────────
# A page dismissed here stops showing on the bar above the prompt and in the
# statusline decide count, in every session. It stays pending in the ledger and
# stays listed in the gcc-mods side pane and the hub, so nothing is lost.
cmd_band() {
  local sub="${1:-list}"; shift 2>/dev/null || true
  local dis="$REG/.band-dismissed.txt"
  mkdir -p "$REG"; touch "$dis"
  case "$sub" in
    dismiss) local slug="${1:?usage: decision-page.sh band dismiss <slug>}"
             [ -f "$REG/$slug/config.json" ] || die "no decision page named $slug" "decision-page.sh pending list"
             grep -qxF "$slug" "$dis" || printf '%s\n' "$slug" >> "$dis"
             printf 'dismissed from the bar: %s (still in the side pane and the hub; undo: decision-page.sh band restore %s)\n' "$slug" "$slug" ;;
    restore) local slug="${1:?usage: decision-page.sh band restore <slug>}"
             grep -vxF "$slug" "$dis" > "$dis.$$.tmp" 2>/dev/null; mv -f "$dis.$$.tmp" "$dis"
             printf 'back on the bar: %s\n' "$slug" ;;
    list)    grep -v '^[[:space:]]*$' "$dis" 2>/dev/null || printf 'nothing dismissed from the bar\n' ;;
    *)       die "unknown band subcommand: $sub" "decision-page.sh band dismiss|restore|list [slug]" ;;
  esac
}

# ── answer (submit-to-wake) ──────────────────────────────────────────────────
# The server writes <slug>/.answer.json when the human clicks Submit. After
# handoff the agent watches for that file (Monitor tool or a poll of this command)
# and reads the answer here: no copy-paste needed. Exits non-zero until submitted.
cmd_answer() {
  local slug="${1:?usage: decision-page.sh answer <slug> [--consume] [--notify]}"; shift 2>/dev/null || true
  local consume=0 notify=0
  while [ $# -gt 0 ]; do case "$1" in
    --consume) consume=1 ;;
    --notify)  notify=1 ;;   # macOS banner confirming the read (no-op off macOS)
    *) die "unknown flag for answer: $1" "decision-page.sh answer <slug> [--consume] [--notify]" ;;
  esac; shift; done
  local f="$REG/$slug/.answer.json"
  [ -f "$f" ] || { printf 'no answer yet for %s%s%s: the human has not hit Submit\n' "$Y" "$slug" "$R" >&2; exit 1; }
  python3 - "$f" "$consume" "$notify" <<'PY'
import json, os, platform, shutil, subprocess, sys
f, consume, notify = sys.argv[1], sys.argv[2] == "1", sys.argv[3] == "1"
ans = json.load(open(f)).get("answer", "")
# Rulings ledger: one line per answer read, so a renderer can tell whether a
# gate it is about to paint was set BEFORE the owner's latest ruling (task-table
# stale-belief check, owner D3c 2026-09-18). Consumed answers otherwise vanish.
try:
    import datetime as _dt
    _slug = os.path.basename(os.path.dirname(f))
    _proj = ""
    try:
        _proj = ((json.load(open(os.path.join(os.path.dirname(f), "config.json"))) or {}).get("origin") or {}).get("project") or ""
    except (OSError, ValueError):
        pass
    with open(os.path.join(os.path.dirname(os.path.dirname(f)), "answers.jsonl"), "a") as _fh:
        _fh.write(json.dumps({"slug": _slug, "project": _proj,
                              "ts": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}) + "\n")
except OSError:
    pass
# macOS notification: title = originating session, subtitle = "answers read",
# body = the page topic. Built-in osascript banner: temporary, auto-dismisses.
if notify and platform.system() == "Darwin" and shutil.which("osascript"):
    origin = {}
    try:
        origin = (json.load(open(os.path.join(os.path.dirname(f), "config.json"))) or {}).get("origin") or {}
    except (OSError, ValueError):
        pass
    slug = os.path.basename(os.path.dirname(f))
    topic, session = origin.get("topic") or "", origin.get("session") or ""
    # lead with the topic (the "which decision"); show the session for
    # multi-session disambiguation without repeating it in the title.
    title = topic or session or slug
    body = f"from {session}" if session and session != title else ""
    esc = lambda s: str(s).replace("\\", "\\\\").replace('"', '\\"')
    script = (f'display notification "{esc(body)}" with title "{esc(title)}" '
              f'subtitle "Claude read your answers"')
    try:
        subprocess.run(["osascript", "-e", script], timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        pass
print(ans)
if consume:
    os.remove(f)   # read-once so a later Submit is detectable as a new file
PY
  # A page whose answer was read is no longer waiting on the owner, whoever
  # forgot to clear it. Left in the ledger it shows as pending in every session.
  cmd_pending clear "$slug" >/dev/null
}

usage() {
  cat <<EOT
${B}decision-page.sh${R}: pre-answered feedback pages a human can answer in one paste

${Y}commands${R}
  ${B}new${R} <slug> [--title "…"]   scaffold a page + print the agent TODO
  ${B}check${R} <slug>               verify: schema · images · renders  ${D}(run before handoff)${R}
  ${B}list${R}                       pages: slug · items · age · url · title
  ${B}open${R} [slug]                open the page (or the hub) in the browser
  ${B}status${R}                     server + page count + pages awaiting an answer
  ${B}serve${R}                      ensure the registry server (pm2, :$PORT)
  ${B}pending${R} <add|clear|list|count> [slug]   mark/unmark "handed off, awaiting the human"
  ${B}band${R} <dismiss|restore|list> [slug]   hide a pending page from the gcc-mods bar and statusline chip (side pane keeps it)
  ${B}answer${R} <slug> [--consume] [--notify]  print the answer the human Submitted (exits 1 until they do); --notify pops a macOS banner
  ${B}rm${R} <slug>                  trash a page
  ${B}archive${R} --older-than <days> [--dry-run]  move unanswered old pages to Archived; nothing is deleted
  ${B}prune${R} --older-than <days>  trash old pages (confirms on a TTY)

${Y}surfaces${R}
  hub   ${C}$HUB${R}   every page, pending first (the kanban Decisions view)
  page  ${C}file://$REG/<slug>/${R}   in bfb, keyboard-first: press ${B}?${R} for shortcuts
  phone ${C}$BASE/<slug>/${R}   the same page over http, for the tailnet

${D}schema + answer-string shape: features/decision-pages.md${R}
EOT
}

case "${1:-help}" in
  new)    shift; cmd_new "$@" ;;
  check)  shift; cmd_check "$@" ;;
  serve)  ensure_server; regen_manifest ;;
  list)   cmd_list ;;
  status) cmd_status ;;
  open)   ensure_server >/dev/null; regen_manifest >/dev/null
          if [ -n "${2:-}" ]; then open -a "Google Chrome" "$(bfb_url "$2")"; else open "$HUB"; fi ;;
  pending) shift; cmd_pending "$@" ;;
  band)   shift; cmd_band "$@" ;;
  answer) shift; cmd_answer "$@" ;;
  compose|parse|reach|submit|seen)
          # bfb's native host spawns this with an almost empty environment, so
          # bun is looked up by its install path when PATH does not have it.
          bun_bin=$(command -v bun 2>/dev/null || true)
          for c in /opt/homebrew/bin/bun /usr/local/bin/bun "$HOME/.bun/bin/bun"; do
            [ -n "$bun_bin" ] && break; [ -x "$c" ] && bun_bin="$c"
          done
          [ -n "$bun_bin" ] || die "bun is not installed" "brew install oven-sh/bun/bun"
          exec "$bun_bin" "$(dirname "$0")/dp.ts" "$@" ;;
  rm)     slug="${2:?usage: decision-page.sh rm <slug>}"
          trash "$REG/$slug" 2>/dev/null && echo "trashed: $slug" || echo "not found: $REG/$slug"
          [ -f "$PEND" ] && { grep -vxF "$slug" "$PEND" > "$PEND.$$.tmp" 2>/dev/null; mv -f "$PEND.$$.tmp" "$PEND"; }
          regen_manifest ;;
  archive) shift; cmd_archive "$@" ;;
  prune)  shift; cmd_prune "$@" ;;
  help|-h|--help) usage ;;
  *) die "unknown command: $1" "decision-page.sh help" ;;
esac

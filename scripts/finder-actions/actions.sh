#!/bin/bash
# The Finder quick actions that need more than one line. Each verb takes the
# files selected in Finder as arguments and reports back with a notification.
# Usage: actions.sh <verb> <files...>
#   contents | repo-path | github | sha | exec | reset-view | taildrop | csync
#   resize | copy-image | pdf <merge|shrink|images>
#   picture <left|right|cutout|text|no-location|pdf> | convert | shrink | to-gif | sound
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
CSYNC="$HOME/Code/Claude/csync/bin/csync"
PICTURE="$HOME/Library/Application Support/finder-actions/picture"
verb="$1"
shift

notify() { osascript -e "display notification \"$1\" with title \"Finder\"" >/dev/null; }

# The folder an action works on: a selected folder itself, or the one holding the file.
target_dir() { if [ -d "$1" ]; then echo "$1"; else dirname "$1"; fi; }

# Shows a list and prints the picked line, or nothing when cancelled. It brings itself to the front, so the
# arrow keys and Return work at once; asking Finder to show it would need a permission of its own.
# PICK_FIRST=1 starts on the first line. The Send lists do not, so a stray Return sends nothing.
pick() {
  osascript -l JavaScript - "${PICK_FIRST:-0}" "$@" <<'JS'
ObjC.import("AppKit");
function run(argv) {
  const app = Application.currentApplication();
  app.includeStandardAdditions = true;
  $.NSApplication.sharedApplication.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  $.NSApplication.sharedApplication.activateIgnoringOtherApps(true);
  const picked = app.chooseFromList(argv.slice(2), { withPrompt: argv[1], defaultItems: argv[0] === "1" ? [argv[2]] : [] });
  return picked ? picked[0] : "";
}
JS
}

# Converts each file with zmedia, which owns the formats and never replaces a file. "made" is what it wrote.
# usage: media <format> <files and zmedia flags...>, flags first
media() {
  local fmt="$1" flags=() f answer
  shift
  while [ "${1#--}" != "$1" ]; do flags+=("$1" "$2"); shift 2; done
  made=() why=""
  if ! command -v zmedia >/dev/null; then notify "zmedia is not installed"; exit 1; fi
  for f in "$@"; do
    answer=$(zmedia "$f" --to "$fmt" ${flags[@]+"${flags[@]}"} --keep-both --json 2>/dev/null)
    if [ "$(jq -r .ok <<<"$answer")" = true ]; then made+=("$(jq -r .output <<<"$answer")"); else why=$(jq -r '.error.message // "Could not be converted"' <<<"$answer"); fi
  done
}

# Says what came of it, and shows the new files in Finder.
made_note() {
  if [ ${#made[@]} -eq 0 ]; then notify "${why//\"/}"; exit 1; fi
  notify "$1${why:+, some skipped: ${why//\"/}}"
  open -R "${made[@]}"
}

bytes() { stat -f %z "$@" | awk '{s += $1} END {print s}'; }
human() { awk -v n="$1" 'BEGIN {if (n >= 1e6) printf "%.1f MB", n / 1e6; else printf "%d KB", n / 1e3}'; }

case "$verb" in
  contents)
    skipped=0
    out=""
    for f in "$@"; do
      if [ -d "$f" ] || [ "$(file -b --mime-encoding "$f")" = "binary" ]; then
        skipped=$((skipped + 1))
        continue
      fi
      if [ $# -gt 1 ]; then out+="==> $f <=="$'\n'; fi
      out+="$(cat "$f")"$'\n'
    done
    if [ -z "$out" ]; then notify "Nothing copied: not a text file"; exit 1; fi
    printf "%s" "${out%$'\n'}" | pbcopy
    if [ "$skipped" -gt 0 ]; then notify "Contents copied, $skipped non-text skipped"; else notify "Contents copied"; fi
    ;;

  repo-path)
    out=""
    for f in "$@"; do
      root=$(git -C "$(target_dir "$f")" rev-parse --show-toplevel 2>/dev/null)
      if [ -z "$root" ]; then notify "Not inside a git repo"; exit 1; fi
      rel="${f#"$root"}"
      rel="${rel#/}"
      out+="${rel:-.}"$'\n'
    done
    printf "%s" "${out%$'\n'}" | pbcopy
    notify "Repo path copied"
    ;;

  github)
    f="$1"
    dir=$(target_dir "$f")
    root=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null)
    if [ -z "$root" ]; then notify "Not inside a git repo"; exit 1; fi
    rel="${f#"$root"}"
    rel="${rel#/}"
    branch=$(git -C "$root" branch --show-current)
    cd "$root" || exit 1
    if ! err=$(gh browse ${rel:+"$rel"} ${branch:+--branch "$branch"} 2>&1); then
      notify "GitHub: ${err//\"/}"
      exit 1
    fi
    ;;

  sha)
    if [ $# -eq 1 ]; then
      shasum -a 256 "$1" | cut -d' ' -f1 | tr -d '\n' | pbcopy
    else
      shasum -a 256 "$@" | pbcopy
    fi
    notify "SHA-256 copied"
    ;;

  exec)
    chmod +x "$@" && notify "Made executable: $# file(s)"
    ;;

  reset-view)
    # Finder keeps a folder's view in memory and writes .DS_Store later, so
    # trashing the file alone changes nothing. Re-apply the default arrangement too.
    d=$(target_dir "$1")
    if [ -f "$d/.DS_Store" ]; then trash "$d/.DS_Store"; fi
    mode=$(/usr/libexec/PlistBuddy -c "Print :StandardViewSettings:IconViewSettings:arrangeBy" "$HOME/Library/Preferences/com.apple.finder.plist" 2>/dev/null)
    osascript "$(dirname "$0")/grid.applescript" "$d" "${mode:-none}" >/dev/null
    notify "View reset to the default (${mode:-none})"
    ;;

  taildrop)
    targets=()
    while IFS=$'\t' read -r _ name state; do
      [ -z "$state" ] && targets+=("$name")
    done < <(tailscale file cp --targets)
    if [ ${#targets[@]} -eq 0 ]; then notify "No Taildrop device is online"; exit 1; fi
    host=$(pick "Send with Taildrop to:" "${targets[@]}")
    [ -z "$host" ] && exit 0
    if err=$(tailscale file cp "$@" "$host:" 2>&1); then notify "Sent to $host"; else notify "Taildrop failed: ${err//\"/}"; exit 1; fi
    ;;

  csync)
    hosts=()
    while read -r h; do hosts+=("$h"); done < <("$CSYNC" --json ls | jq -r '.hosts | to_entries[] | select(.value.status == "online") | .key')
    if [ ${#hosts[@]} -eq 0 ]; then notify "No csync host is online"; exit 1; fi
    host=$(pick "Send with csync to (lands in Downloads/csync):" "${hosts[@]}")
    [ -z "$host" ] && exit 0
    # A person clicked this, but Finder gives it no terminal, which csync reads as an agent.
    if err=$(CSYNC_ACTOR=human "$CSYNC" push "$host" "$@" 2>&1); then notify "Sent to $host"; else notify "csync failed: ${err//\"/}"; exit 1; fi
    ;;

  resize)
    # Asks once for a width ("1200") or a scale ("50%"), keeps the aspect ratio,
    # and writes "name (resized).ext" beside each image.
    # RESIZE_TO skips the dialog, for running it from a terminal.
    answer="${RESIZE_TO:-$(osascript -e 'text returned of (display dialog "New width in pixels, or a percentage:" default answer "50%" with title "Resize Image")' 2>/dev/null)}"
    [ -z "$answer" ] && exit 0
    done_n=0
    for f in "$@"; do
      w=$(sips -g pixelWidth "$f" 2>/dev/null | awk '/pixelWidth/ {print $2}')
      [ -z "$w" ] && continue
      case "$answer" in
        *%) target=$(( w * ${answer%\%} / 100 )) ;;
        *) target="$answer" ;;
      esac
      stem="${f%.*}"
      ext="${f##*.}"
      out="$stem (resized).$ext"
      n=2
      while [ -e "$out" ]; do out="$stem (resized $n).$ext"; n=$((n + 1)); done
      sips --resampleWidth "$target" "$f" --out "$out" >/dev/null && done_n=$((done_n + 1))
    done
    notify "Resized $done_n image(s)"
    ;;

  copy-image)
    # Puts the picture itself on the clipboard, so it pastes into chats and docs as an image.
    osascript -l JavaScript -e 'ObjC.import("AppKit"); function run(a){ const img = $.NSImage.alloc.initWithContentsOfFile(a[0]); if (img.isNil()) return "no"; const pb = $.NSPasteboard.generalPasteboard; pb.clearContents; pb.writeObjects($([img])); return "ok"; }' "$1" | grep -q ok && notify "Image copied" || notify "Not an image"
    ;;

  picture)
    out=$("$PICTURE" "$@" 2>/dev/null)
    code=$?
    if [ "$1" = pdf ] && [ $code -eq 0 ]; then open -R "$out"; exit 0; fi
    notify "${out:-Could not be done}"
    exit $code
    ;;

  convert)
    # The Convert app knows what every kind of file can become, runs the command for it and says what came of it.
    app="$HOME/Applications/Convert.app/Contents/MacOS/Convert"
    if [ ! -x "$app" ]; then notify "Convert is not installed"; exit 1; fi
    formats=() window="Open in Convert"
    while read -r f; do [ -n "$f" ] && formats+=("$f"); done < <("$app" --targets "$@" 2>/dev/null)
    # CONVERT_TO skips the list, for running it from a terminal.
    fmt="${CONVERT_TO:-$(PICK_FIRST=1 pick "Convert to:" ${formats[@]+"${formats[@]}"} "$window")}"
    case "$fmt" in
      "") ;;
      "$window") open -b dev.convert.mac "$@" ;;
      *)
        # It prints each command and the file it made; the files are shown in Finder.
        made=()
        while read -r f; do [ -f "$f" ] && made+=("$f"); done < <("$app" --to "$fmt" "$@")
        [ ${#made[@]} -eq 0 ] && exit 1
        [ -n "${CONVERT_TO:-}" ] && printf "%s\n" "${made[@]}" || open -R "${made[@]}"
        ;;
    esac
    ;;

  shrink)
    # A copy at most 2000 px on its long side (a film: 1280, a GIF: 480), kept only when it is smaller.
    all=() before=0 after=0
    for f in "$@"; do
      case "$(tr '[:upper:]' '[:lower:]' <<<"${f##*.}")" in
        mp4|mov|m4v|webm|mkv) media mp4 --max-side 1280 "$f" ;;
        gif) media gif --max-side 480 "$f" ;;
        *) if sips -g hasAlpha "$f" 2>/dev/null | grep -q "hasAlpha: yes"; then media png --max-side 2000 "$f"
           else media jpg --max-side 2000 --quality 75 "$f"; fi ;;
      esac
      [ ${#made[@]} -eq 0 ] && continue
      if [ "$(bytes "${made[0]}")" -ge "$(bytes "$f")" ]; then trash "${made[0]}"; why="Already small"; continue; fi
      all+=("${made[0]}")
      before=$((before + $(bytes "$f"))) after=$((after + $(bytes "${made[0]}")))
    done
    made=(${all[@]+"${all[@]}"})
    made_note "$(human $before) to $(human $after)"
    ;;

  to-gif) media gif "$@"; made_note "GIF made: ${#made[@]}" ;;
  sound) media m4a "$@"; made_note "Sound saved: ${#made[@]}" ;;

  pdf)
    job="$1"
    shift
    if out=$(osascript -l JavaScript "$(dirname "$0")/pdf.js" "$job" "$@" 2>&1); then
      open -R "$(printf "%s" "$out" | head -1)"
    else
      notify "PDF: ${out//\"/}"
      exit 1
    fi
    ;;

  *)
    echo "unknown verb: $verb" >&2
    exit 2
    ;;
esac

#!/usr/bin/env bash
# pick.test.sh: checks pick.sh in a real terminal, the one place its gum confirm can be seen to misbehave.
#
# Run: bash ~/.claude/scripts/tui/pick.test.sh
#
# A confirm asked once per row of a `while read` loop must leave the loop's remaining rows alone
# and wait for each key press.
set -u
here="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for dep in tmux gum; do
  command -v "$dep" >/dev/null 2>&1 || { printf 'SKIP  pick.test.sh needs %s\n' "$dep"; exit 0; }
done

work="$(mktemp -d)"
cat > "$work/loop.sh" <<EOF
#!/usr/bin/env bash
. "$here/colors.sh"; . "$here/tty.sh"; . "$here/require.sh"; . "$here/pick.sh"
while IFS= read -r row; do
  echo "row \$row"
  tui_confirm "note on \$row?" 2>/dev/null; echo "answer \$row \$?"
done <<< \$'a\nb\nc'
echo "loop done"
EOF

out="$(bash "$here/smoke.sh" --by-path --may-exit --wait 1 --keys n --keys y --keys n \
  --expect "answer a 1" --expect "answer b 0" --expect "answer c 1" --expect "loop done" -- bash "$work/loop.sh")"
rc=$?
if [ "$rc" -eq 0 ]; then
  printf 'PASS  a confirm inside a read loop waits for each key and keeps every row\n'
else
  printf '%s\nFAIL  a confirm inside a read loop lost rows or answered without a key press\n' "$out"
fi
[ "$rc" -eq 0 ] || exit "$rc"

# Inside fzf the same call asks in a box, and the list is still there behind it and after it.
command -v fzf >/dev/null 2>&1 || { printf 'SKIP  the box inside fzf needs fzf\n'; exit 0; }
cat > "$work/ask.sh" <<EOF
#!/usr/bin/env bash
. "$here/colors.sh"; . "$here/tty.sh"; . "$here/require.sh"; . "$here/pick.sh"
if tui_confirm "drop \$1?"; then printf 'clear-screen+change-header(dropped %s)' "\$1"; else printf 'clear-screen+change-header(kept %s)' "\$1"; fi
EOF
chmod +x "$work/ask.sh"
cat > "$work/list.sh" <<EOF
#!/usr/bin/env bash
printf 'alpha, the first row of the list\nbeta, the second row of the list\n' | fzf --no-input --header start --bind "x:transform($work/ask.sh {})"
EOF
box() {
  if out="$(bash "$here/smoke.sh" --by-path "$@" -- bash "$work/list.sh")"; then return 0; fi
  printf '%s\nFAIL  the confirm box inside fzf: %s\n' "$out" "$*"; exit 1
}
box --keys x --expect "drop alpha, the first row of the list?" --expect "beta"
box --keys x --keys y --expect "dropped alpha, the first row"
box --keys x --keys n --expect "kept alpha, the first row"
box --keys x --keys Enter --expect "kept alpha, the first row"
printf 'PASS  a confirm inside fzf asks in a box, and enter means no\n'


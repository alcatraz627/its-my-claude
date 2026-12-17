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
exit "$rc"

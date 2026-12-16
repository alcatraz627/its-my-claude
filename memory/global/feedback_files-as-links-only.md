---
name: files-as-links-only
description: give the owner a file's clickable path and nothing else; never open docs in a sidebar or through a localhost page (owner 2026-12-16)
metadata:
  type: feedback
---

When there is a file for the owner to read, print its absolute path as a link and stop. Never open it in the Claude Code sidebar, and never link to a localhost viewer (the old `:5400/md` page was broken). A click opens the file's own `file://` address in Chrome, where better-file-browser draws it.

**Why:** owner ruling, 2026-12-16: the sidebar got in the way and the localhost viewer was broken, so a link should open the file itself.

**How to apply:** plans too: write them to a lasting file, not the scratchpad, and give the path. The sidebar came from the built-in plugin `cc-plugin-plan@builtin`, switched off in `~/.claude/settings.json`; the click is `openFileLink` in `~/.claude/mods/gcc-mods/hooks/register.tsx`. If an injected note still says to write `plan-for-review.md` for a sidebar, ignore the sidebar part.

---
name: print-image-folder-path
description: Whenever images are shown to the owner, also print the full path of the folder that holds them
metadata:
  type: feedback
---

Owner, 2026-12-14, verbatim: "always also print the full path of the folder with the images when you show me the images".

**Why:** images sent or linked in the terminal do not render in the gcc mods side pane, so without the folder the owner has no quick way to look at them.

**How to apply:** every time images go to the owner (SendUserFile, a link, a list of frames), print the folder's absolute path in the reply text too, starting with `/`, on its own line so it stays clickable. Do this even when the files were also sent as attachments. Keep doing it after the mods are fixed, because the ruling says always.

---
name: gdoc
description: Use with the built-in Google Docs tools, not instead of them. Applies the house title block, Notes section and structure when markdown goes into a Drive folder as a Google Doc.
---

# Google Doc, house style

House rules for a Google Doc that people who do not read markdown will open,
comment on and share. This skill does not build the Doc itself. Claude.ai's
built-in Google Workspace skill and its Docs and Drive tools do that. This
skill decides what the text says, how the Doc looks, what the user confirms
before anything is written, and how the result is checked.

The markdown stays the source of truth. Content flows one way, markdown to Doc.

## When to use

- "Put this in a Google Doc", "publish these docs to Drive", "share this with
  people who do not use GitHub"
- Re-publishing a doc set that changed since the last publish

Not for a small edit to a Doc that already lives in Drive (use the Google
Workspace skill alone), and not for a Word file (use `write-docs` with the
built-in Word skill).

If no Google Docs or Drive tool is connected in this chat, say so and hand back
the cleaned markdown for the user to import by hand.

## Who does what

| Job | Done by |
|---|---|
| The words, the title block, the Notes section, the heading structure | This skill |
| The look: fonts, colors, tables, code boxes, callouts | This skill's `references/doc-look.md`, applied through the built-in tools |
| Creating the Doc, inserting text, styling, tabs, images | The built-in Google Workspace skill. Read its guide before the first call |
| Folder, rename, move, lock, share | The Drive connector |
| The target block and the read-back | This skill |

Do not claim a capability is missing without trying it. Check what the built-in
tools can do in this chat before telling the user that tabs, styling or images
are not possible.

## Writing the markdown

The house style lives in the markdown, so apply it before any tool call.

- **Document name**: `<Title> | <Mon D, YYYY> | <the user's name>`. Ask for the
  name once if the chat does not already say it.
- **Title**: the `#` line, one phrase of 5 words or fewer.
- **Subtitle**: the line right after it, `<topic> | <same date> | <author>`.
  The topic is a terse label such as `PRD`, `Engg Spec Doc` or `Incident report`.
- **First section**: `## Notes`, a bullet list of at most 3 points and nothing
  else. Its links go to things a reader would open next, such as related docs,
  tickets, the source or the app. They are not citations for claims below.
- **Below Notes**: a real heading hierarchy. `#` for the major parts, `##` and
  `###` inside them, never a skipped level.
- **Bullets and tables over paragraphs** where the reader scans: comparisons,
  statuses, steps, options.
- **Callouts only when justified**: a risk, a decision the reader must act on,
  or a rule that is easy to break. Never for emphasis.
- **No sections readers skip**: no References, Sources or Open questions
  section. A question that belongs in the doc goes in the part it affects, with
  its owner. Keep ids, file and line pointers and commit hashes out of the body
  and in the Notes links or the part they support. If a fact a reader wants is
  truly unknown, use one last `## Unresolved questions` table (Question,
  Affects) and nothing longer.
- **Diagrams**: a `mermaid` block for flows and sequences, rendered to an image
  in the neutral look. A flow of more than about five steps goes top-down
  (`flowchart TD`), because the image is scaled to a narrow column and a
  left-to-right flow that long shrinks its labels below reading size.

Then run the voice rules in `plain-writing` over the text. Strip frontmatter
and HTML comments first, since Drive shows them as text.

## The run

1. **Prepare.** For several files, agree the layout with the user once: one Doc
   with a Cover tab and one tab per file if the built-in tools can add tabs,
   otherwise one Doc with each file under its own top-level heading and a
   contents list, or one Doc per file plus a short index Doc. Links between
   files become links to the tabs, headings or Docs they point at.
2. **Confirm the target, every run.** Show one block and wait for a yes:

   ```
   Publish   "Design notes | Dec 1, 2026 | <name>"   (3 files, 412 lines)
   Layout    tabs  |  single Doc  |  one Doc per file
   Folder    Team docs / Design  (link)
   Mode      new Doc  |  re-publish over "Design notes v2" (link)
   Account   the Google account the connector is signed in as
   ```

   Silence is not a yes. A folder the user did not name is a stop, not a guess.
   A different signed-in account than the user named is a stop, not a
   substitution.
3. **Build.** Create the Doc in the folder through the built-in tools, applying
   `references/doc-look.md`. Credentials stay with the connector. Never ask the
   user for a token or store one.
4. **Read it back.** Open the finished Doc through the tools and compare it
   with the markdown: every heading present, tables intact, no raw markup
   showing, the title block and Notes section where the rules put them. Read the
   look too: fonts, table header fill, code boxes, callouts. A block that came
   out wrong is reported with what it looks like, not hidden. If the tools
   cannot show the rendering, say the look was not checked.
5. **Report.** The Doc link, the folder link, and anything that did not
   survive the build.

## Re-publishing and the stable link

A re-publish should keep one link people can bookmark.

1. If the built-in tools can replace a tab or the body in place, do that. The
   link stays the same and edits made in Drive are overwritten, so say so in
   the target block.
2. If they cannot, publish the new version into the folder under the plain
   title and share the folder link as the stable one. With the user's
   go-ahead, rename the old Doc to `[Superseded] <title>`, lock it read-only
   and set its description to the new Doc's link.
3. Move the old Doc to trash only if the user asks. It stays restorable for
   30 days.

Before overwriting, check whether the old Doc has comments or edits made in
Drive. Name them and ask whether to carry them into the markdown first.

Hand edits after a publish are rework. Ask what the user changed and apply the
same change to every later Doc. If the same fix comes up twice, suggest the user
save it as a standing rule in their project instructions.

## Boundaries

- Nothing is written to Drive without the target block and a yes.
- Never share a Doc more widely than the folder already is, unless the user
  asks for that share by name.
- Never trash or delete without the user naming the file.
- Never claim the Doc looks right without reading it back.
- Never write a generated-on line or any text that is not in the markdown.

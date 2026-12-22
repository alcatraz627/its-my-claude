---
name: ui-showcase
description: Shows a product or one feature on a single HTML page of real pictures (screens, flows, design system, themes, variants, practices, gaps). Use when the owner wants to see all of it at once. Not for something unbuilt (/mock-app) or one screen's faults (/ui-gripe).
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
user-invocable: true
argument-hint: "<product or feature> [--only screens,flows,...] [--out DIR]"
---

## Brief

`/ui-showcase` makes one page that shows a product as it really is: every screen in every size and look, the main flows step by step, the design system as measured from the running product, the themes, and a plain verdict on which good practices it keeps. It exists because the owner decides by looking, and a product is never on one screen. Everything drawn comes from the running product, so the page can be trusted; what was not checked says so.

## Step 0

Read `~/.claude/skills/GUIDELINES.md` and the `## ui-showcase:` entries in `~/.claude/skills/runtime-notes.md`. Then `~/.claude/conventions/ui-brief.md` and `~/.claude/conventions/pages.md`. If the product has a `showcase.json` from an earlier run, start from it.

**Intake:** run `~/.claude/skills/shared/intake.md` with guide `screen`, or carry the `INTAKE` block you were handed. Fit: This shows what exists. Something unbuilt is `/mock-app`, and one confusing screen is `/ui-gripe`.

## Usage

```
/ui-showcase <product>                    everything in the table below
/ui-showcase <feature>                    the same, for one feature's screens and flows
/ui-showcase <product> --only flows,gaps  fill only those parts of showcase.json; Overview is always there
/ui-showcase <product> --out DIR          keep the pictures and the page in DIR
```

Default folder: `<project>/.claude/output/<YYYYMMDD>-showcase-<name>/`, or `~/.claude/assets/reports/<YYYYMMDD>-showcase-<name>/` from the gcc.

## What goes on the page

| Section | Holds | Leave it out when |
|---|---|---|
| Overview | What it is in one sentence, the best picture, the three gaps worth fixing first | never |
| Screens | Each screen once, grouped into the segments of the product (what a person is there to do), each with its variants: every size, dark and light, and the states that look different | never |
| Flows | Each thing people come to do, most common first, one picture a step | the feature is a single screen |
| Design system | What each colour means, then sizes, gaps, corners, depth and speeds as counted, with the unnamed ones marked, and the parts in their states | never; for a native app take the values from its token files |
| Themes | The same screen in each theme, what sets each apart, and how a person switches | there is one theme |
| Variants | An open choice as two to six pictures side by side, one of them recommended | nothing is open |
| Practices | A rule, where it comes from, whether it holds here, and what was run or seen | never |
| Gaps | What is wrong as a person meets it, what it costs, the fix | none were found; the overview then says so |

Take the practices from the owner's own rules first (`~/.claude/conventions/ui-brief.md`, `visual-design.md`, `shared-keys.md`, the project's rulings), then from the platform the product lives on. Eight to fifteen rules is enough. A generic rule the owner has never asked for stays out.

## Taking the pictures

1. **List the screens and flows from the code**, not from memory: routes, views, panes, sheets, settings. Save it as `screens.txt` in the showcase folder, for the check at the end.
2. **Use made-up data that looks lived in.** A fixture or a stand-in API with realistic names, long texts and mixed ages. Never the owner's private records, and never a customer's name.
3. **Write one capture script** in the showcase folder. It opens each screen at each size (`desk` 1440 by 900 and `phone` 390 by 844 unless the product has others) in dark and light, walks each flow, takes each part at rest and in use, and calls `census(page)` from `~/.claude/skills/ui-showcase/scripts/measure.py` on every screen. It writes `measured.json` as `{"dark": merge([...]), "light": merge([...])}`. Run it with `uv run --with playwright python3`. A native app is captured with its own render command or `screencapture` of its window, after an `s4s` turn when that needs the screen.
4. **Open the pictures.** Read at least one of every screen, every flow whole, and every theme. A picture that caught a half-drawn screen, an empty list, an old state, or a real person's or customer's name is taken again.

`uv run --with playwright python3 ~/.claude/skills/ui-showcase/scripts/measure.py URL --out measured.json` measures a single page when there is no capture script.

## Writing and building it

`python3 ~/.claude/skills/ui-showcase/scripts/build.py --example` prints a `showcase.json` to copy. Fill it, then:

`uv run --with pillow python3 ~/.claude/skills/ui-showcase/scripts/build.py FOLDER`

- A caption is the screen's name and at most one short sentence. The picture does the work.
- A flow step says what the person does or sees, in under ten words.
- A practice's verdict is `holds`, `partly`, `fails` or `not checked`. Its proof is something run or looked at in this run. An empty proof makes it `not checked`.
- A gap is written as the person meets it, never as code.
- `design.named` holds the sizes, gaps and corners the product's own token files name. The page marks every value in use that is not among them.
- The build stops when a named picture is missing, and leaves out a section with nothing in it.

A look that is still open belongs in `/mock-app variants`; bring its pictures into the Variants section and link the decision page there.

## Checking the page

1. `uv run --with playwright python3 ~/.claude/scripts/pages/check_page.py PAGE --out DIR` passes.
2. `uv run --with playwright python3 ~/.claude/skills/ui-showcase/scripts/walk.py PAGE DIR` passes. It opens every tab in dark and light and steps the picture viewer. Read its pictures.
3. Compare `screens.txt` with the page. Each missing one is added or named in the reply.
4. Give the owner the page's `file://` path, the number of screens and flows, the top gap, and what was not checked.

## Boundaries

- It shows and judges; it changes nothing in the product. Fixes are offered after.
- No picture is drawn, retouched or taken from a design file. Something unbuilt goes to `/mock-app`.
- The page stays on this machine. Publishing it needs the owner's own words.

## Validation

Efficacy is whether the owner can see the whole product, and decide something, without opening it. Checks: (1) every screen in the code's list is on the page or named as missing; (2) two verdicts picked at random hold when their proof is repeated (the build already turns an empty proof into `not checked`); (3) the page was looked at in dark and light, with the paths of those pictures in the reply. Whether the owner's next message was about the product or about the page goes in the runtime note.

## Runtime notes and ledger

Prepend a `## ui-showcase:` entry with `bash ~/.claude/skills/shared/prepend-runtime-note.sh ui-showcase <entry.md>` when the run taught something. Then `bash ~/.claude/scripts/skill-log.sh record ui-showcase --task "<product>" --outcome unknown --corrections 0 --note "screens=<n> flows=<n> gaps=<n> notchecked=<n>"`.

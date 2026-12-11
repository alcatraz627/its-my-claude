# Design doc template

The doc's fixed shape. A worked example is the shared sign-in design
(`~/Code/Versable/versable-auth/notes/design-v2.md`); its section names are one instance, so adapt
them to what the design is about (a service, a pipeline, a CLI, a migration).

## Headings

| Level | Use | Numbered |
|---|---|---|
| `#` | One tab | Yes: `# 1. Cover`, `# 2. Proposal`, `# 3. ...` |
| `##` | A section in a tab | Yes: `## 3.1` |
| `###` | A subsection, only when needed | Yes: `### 3.1.1` |
| `####` | Detailed notes | No |

- Tabs 1 and 2 are always the Cover and the Proposal. Tabs 3 and up are topic tabs, grouped under "Deep-Dive" when published.
- Every tab after the Cover opens with a linked list of its sections (`tools/renumber.py` writes it).
- A blank line always separates a list or table from the next paragraph.
- New cross-references can be written as `[[Tab › Title]]`; `tools/renumber.py` turns them into numbered links.

## 1. Cover

In this order:

1. An author and date line: `Written by [Name](mailto:...) · [Mon D, YYYY](date:YYYY-MM-DD) · <status>`. These become person and date chips in Google Docs.
2. **TL;DR**: one or two formal sentences. The first defines the whole thing; the second, when needed, answers the first question a reader will have.
3. **Read if you have**: labelled bullets for 5 minutes (this tab), 15 minutes (the Proposal, which covers the technical side too) and a deep dive (linked tabs).
4. **The design**: 5 to 7 numbered points. Each opens with a bold lead-in stating the point, then the detail that answers the first question a reader would ask, with a link to where it is explained.
5. **For engineers**: the same form.
6. **Today and target**: a table of Area, Current state, Target state, written neutrally, with one line naming where the evidence lives.
7. **What changes for whom**: one row per audience.
8. **What does not change.**
9. **Next step.**

## 2. Proposal

It stands alone: a reader who opens only tabs 1 and 2 can discuss the design, the technical side included. Links lead to more detail, never to the only place a fact lives. Drop a section only when the design has nothing for it.

| Section | Holds |
|---|---|
| Premise | Why this exists, from today's state |
| Goals and non-goals | Non-goals are work this stream could take on but leaves out, each with how it would be added later |
| Principles | Bullets, each with a bold one or two word key, such as **Fail closed:** |
| Why the chosen technology | The alternatives in a table: what each is, what it gives, why not chosen |
| Actors | Who and what uses or connects to the system, and how |
| How it works | A top-to-bottom Mermaid diagram and an "Area, In short, Detail" table |
| What a consumer writes | What an integrator, user or calling system writes: real setup, the core calls, one real config example |
| Security and failure, in short | A question and answer table |
| Defaults and options | What works out of the box, and what each option costs |
| Key trade-offs | The few that matter |
| Cost | Running cost when there is one, a smallest viable version, and a table of human work |
| Availability and performance | Recommended values, never hard targets, and what replaces them |
| Risks | With a Class column |
| What must be confirmed | Each assumption with its check and fallback |
| Extensions | What can be added later, and what each needs |
| The build plan, in short | Waves, each with its pause point |
| What changes in each part | One row per affected component, team or system |

## 3 and up. Deep-dive tabs

Choose by what the design has. A typical set: Architecture, Data model, Flows and use cases, Integration and code, Adoption per affected part, Operations, Implementation waves, Trade-offs (with Known concerns), Glossary.

- **Implementation waves**: each wave has entry conditions, the work, exit checks, a rollback, and a breakpoint where work can pause for weeks.
- **Known concerns**: issues the design names but does not solve yet, each with a direction or "none yet".
- **Links**: every named record links to its schema, and every named component to its section.
- **Code**: in each language the system supports, commented, setup shown apart from use.
- **Evidence**: a claim about today's system cites where it was checked.

## Writing

- Formal, terse and neutral. No casual phrasing and no AI tells: `doc-voice-gate.py` and `prose-lint.py` are the instruments.
- Dense: each line states the idea and answers the obvious next question; it never repeats what was already said.
- The owner's formats are deliberate and survive every pass: bold lead-ins, bold `Key:` labels, labelled bullets.
- Values the design cannot know yet are "recommended", never targets, and say what will replace them.
- No session dates, plan codes or review history inside the doc. That lives in the run folder.
- A file outside the doc is named in words when the doc goes to the portal, because the portal turns a bare `name.md` into a link.

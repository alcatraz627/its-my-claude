# What to read, for the owner

Most of `~/.claude` is written for agents: rules they load, hooks that check them, and notes
they leave each other. This page lists the few docs worth your time, grouped by what you
want to do. Each line says when to read it.

Agents: when you add a doc the owner would act on (a setting they change, a switch they
flip, a ruling they gave), add one line here. Leave agent-only docs out.

## Steering agents

| Doc | Read it when |
|---|---|
| `GLOSSARY.md`, section "The principal–agent frame" | You want the words that tell an agent it has drifted (intent, validate me, deliberate) |
| `NAMESPACE.md` | You want the 14 words for the parts of the gcc |
| `rules/literal-request-over-intent.md` | An agent did what you said and not what you meant |
| `rules/owner-decisions-go-through-a-wizard.md` | You get questions in a list instead of one decision page |
| `rules/goal-statement-on-starting-work.md` | You want to know what the `/goal` line an agent prints is for |

## Spending: models, sub-agents and usage

| Doc | Read it when |
|---|---|
| `features/appetite.md` | You want one picture of leans, sub-agent settings, pacing and keep-warm together |
| `features/leans.md` | You want more or less of a model or a way of working |
| `features/usage-weekpace.md` | You set the weekly aim and want to know what agents do near it |
| `features/usage-speedbumps.md` | You want to know what happens as the 5-hour window fills, and how hibernating works |
| `features/keepwarm.md` | A session went cold, or was kept warm when you did not want it |
| `features/usage-policy.md` | You want to snooze a usage warning for a while |

## What agents may do

| Doc | Read it when |
|---|---|
| `features/agent-policy.md` | You want to allow or block something (push, deploy, post to Slack), everywhere or in one repo |
| `rules/git.md` | You get an `approve push` line and want to know why |
| `rules/no-unasked-artifact-publish.md` | You want to know when an agent may put a page on claude.ai |
| `rules/never-modify-anthropic-credentials.md` | An agent hands you a command to change an API key |
| `features/api-tokens.md` | You add or rotate a Linear, GitHub, Slack or Render token |

## Your screens and your queue

| Doc | Read it when |
|---|---|
| `features/mac-app-switchboard.md` | You want to know what Switchboard does and where its settings live |
| `features/decision-pages.md` | An agent sends you a decision page and you want to know how answering works |
| `features/weekly-tags.md` | You run the Tuesday session, or want to leave something for it |
| `features/gcc-gh.md` | You see a PR status word (CLEAR, FINDINGS_OPEN) and want what it means |
| `features/proposals.md` | You want the backlog of improvements agents filed |
| `features/daily-run.md` | You want to know what runs every day and how you hear about it |

## How agents build screens

General rules come first and apply to every app. An app's own design system narrows them, and wins where the two differ.

| Doc | Read it when |
|---|---|
| `conventions/ui-brief.md` | You want the rules every screen, page and small tool is held to, each with its check. A hook hands it to an agent on its first UI edit |
| `conventions/pages.md` | You want to know where something gets shown (markdown, local page, decision page, claude.ai) and the kit every HTML page uses |
| `conventions/visual-design.md` | You want the colour, layout and hierarchy reference behind the rules |
| `conventions/ui-charter.md` | A screen keeps coming back for review and you want its rulings kept in one dated place |
| `~/Code/Claude/switchboard-mac/docs/design-system.md` | You want Switchboard's own tokens, parts, which control fits which job, and the never list. Settings › Design system draws it live |

## Sessions, mistakes and switches

| Doc | Read it when |
|---|---|
| `features/context-retention.md` | You want `/core-dump` and `/catchup` explained, or why a session compacted |
| `skills/away/SKILL.md` | You are stepping away and want to know what the session does meanwhile |
| `features/atone.md` | You correct an agent and want the mistake kept, with `/atone` and `/affirm` |
| `features/owner-signals.md` | You want to know which of your words an agent captures on its own |
| `features/session-plugs.md` | You want to see, or mute, what gets added to a session; `/plugs` shows it live |

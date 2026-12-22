# Global Memory Index

<!-- Cross-project memories. scripts/hooks/memory-reach.py injects this index at every session start. See README.md for format. -->

## User Profile
- [User Profile](user_profile.md): Terminal-first macOS developer; vim-style nav; prefers CLI tools and dark mode

## Feedback: PR Reviews
- [Stingy with Clanky; Opus reviews by budget](feedback_stingy-clanky-local-gpt-reviews.md): few Clanky rounds; Opus reviews are welcome, doubled week through 2027-01-05 so use Opus freely; past 95% of the week (80% after that date) use Sonnet or sol and ask first (owner 2026-12-22)
- [Clanky local trigger](feedback_clanky-local-trigger.md): start Clanky reviews with local clanky-review.py; a /claude-bot review PR comment is discouraged, not banned <!-- for: ~/Code/Versable, ~/Code/_wt -->
- [PR title: start from pr-title.py](feedback_pr-title-start-from-tool.md): run the tool before gh pr create and edit its title; never hand-roll first; tags are free (owner 2026-12-03)

## Feedback: UI
- [Design system before look work](feedback_design-system-before-look-work.md): Frontdesk and Switchboard looks are stopped until a basic design system is planned with the owner; feature fixes are fine (owner 2026-12-16)
- [Kit releases bump the last number only](feedback_kit-patch-bumps-only.md): versable-builder kit goes 0.8.0 to 0.8.1; the middle number only on the owner's word (owner 2026-12-07) <!-- for: ~/Code/Versable, ~/Code/_wt -->
- [Internal tools get real UI](feedback_internal-tools-get-real-ui.md): small tools get a full design pass; the page check is not enough; start from conventions/ui-brief.md
- [Home is the one index](feedback_home-is-the-one-index.md): every device's pages list on <device>:5000 via app files; never build another hub page (owner 2026-12-11)

## Team Decisions
- [Forge and foundry paused](project_forge_foundry_paused.md): owner 2026-10-30, no new work on versable-forge-v6 or versable-foundry; only basic docs cleanup and pruning <!-- for: ~/Code/Versable, ~/Code/_wt -->

## Reference
- [Repo census 2026-09-30](reference_repo_census.md): every versable-git and alcatraz627 repo classified with evidence. Reuse it before surveying repos.
- [Test logins](reference_test-logins.md): Speedway FLIP and F3 accounts, Walmart test account. Read before any browser test or login ask. <!-- for: ~/Code/Versable, ~/Code/_wt -->
- [Versable team](reference_versable-team.md): who is on the team, role and technical level (Divyam: PM, onboarded 2026-11-30). Read before writing setup docs or answering a teammate's how-to. <!-- for: ~/Code/Versable, ~/Code/_wt -->
- [PIES and ACES data classes](reference_pies_aces_data_classes.md): what data classes an auto part needs for a PIM, and what stayed unconfirmed. Read before defining "PIM ready". <!-- for: ~/Code/Versable, ~/Code/_wt -->

## Feedback: Communication & Autonomy
- [Challenge user requests](feedback_challenge_user_asks.md): Push back on suboptimal asks; be opinionated, not a yes-machine
- [Autonomous mode](feedback_autonomous.md): Prefers fully autonomous operation; batch work, use background agents
- [Decide reversible steps yourself](feedback_decide-reversible-steps-yourself.md): reversible in-lane calls are the agent's, reported after; a turn that waits names the next action if no reply comes (owner rulings 2026-11-05 to 11-26)
- [Owner steps come with commands](feedback_owner-steps-come-with-commands.md): every owner-only step gets plain instructions plus the exact commands, checked first; never just a description (owner 2026-12-08)
- [Owner credentials mean sign in](feedback_owner-credentials-mean-sign-in.md): the owner hands over a login for a system they run and says use it, so sign in, production included; never refuse or hand back a script
- [No speculative output descriptions](feedback_agent_output_descriptions.md): Agents producing files: return path only, don't describe visual design
- [Skip Learn by Doing](feedback_no_learn_by_doing.md): Don't use scaffolded learning prompts for simple mechanical tasks
- [Proactive question ownership](feedback_proactive_question_ownership.md): Own meta-questions (project ceiling, user-stories, safety nets); ASK + RE-ASK + save answers; user explicitly endorses re-asking
- [Outside sources with a grain of salt](feedback_outside-sources-grain-of-salt.md): literature, vendor pages and existing tools are leads with a stated trust level, never authority
- [Print the image folder path](feedback_print-image-folder-path.md): when showing images, also print the full path of their folder in the reply (owner 2026-12-14)
- [Files as links only](feedback_files-as-links-only.md): print a file's clickable path and stop; never a sidebar, never a localhost viewer; it opens as file:// in Chrome (owner 2026-12-16)
- [/tag files without asking](feedback_tag-file-without-asking.md): on /tag, pick the home and file it; report after; never re-raise an unanswered tag ask

## Feedback: Task Framing & Scope
- [Asks keep their context](feedback_asks_keep_context.md): Never surface an owner ask stripped of its context or merged across work; "I am not a dumb meat proxy"
- [Maximalist ≠ ambitious](feedback_ambitious_vs_maximalist.md): Wide-and-flat works for agents; tall-stacked dependent layers fail (tower without spine)
- [Propose safety nets](feedback_propose_safety_nets.md): Surface missing safety nets (idempotency, dry-runs, diff previews, undo) ASAP, even on existing projects; over-suggesting is fine, missing is regrettable

## Feedback: Workflow, Efficacy & Tool Routing
- [Efficacy over speed](feedback_efficacy_over_speed.md): Judge tools/models/agents by efficacy (result-per-user-effort), not tok/s; willing to dedicate resources for ballpark efficacy
- [Structure over one-shotting](feedback_structure_over_oneshot.md): One-shotting is a fantasy; a failed one-shot wastes more than plan→implement→review. Default to structure on non-trivial work
- [Work-routing triad ("just use chatgpt")](user_work_routing_triad.md): Routes by ease–effort–output: trivial one-offs → ChatGPT/small `lm`; structured heavy work → the agent. "Just use chatgpt" = light task, not a knock on the agent

## Feedback: Verification & Testing
- [Always test small sample first](feedback_always_test_small_sample.md): MANDATORY: test every transform on 2-3 rows before full run
- [Verify before refactoring](feedback_verify_before_refactoring.md): Spot-check 2-3 targets against actual code before starting cleanup
- [Verify imports before reporting](feedback_verify_imports.md): Check import sites and actual usage before reporting audit findings
- [Respect human comments](feedback_respect_human_comments.md): Ask before changing human-commented code; verify each change independently
- [Test naming conventions](feedback_test_conventions.md): Prefer generic reusable tests with specific naming conventions

## Feedback: Git & Session
- [Link related issues and PRs](feedback_link-related-issues-prs.md): Fixes/Refs lines and follow-up numbers in bodies, cross-repo too (owner 2026-12-09)
- [No commit unless asked](feedback_no_commit_unless_asked.md): Only commit when user says "commit" explicitly; "don't push" means no git ops
- [Session continuity](feedback_session_continuity.md): Long sessions with frequent compaction; relies on /catchup and /core-dump
- [Check bfb comments before asking](feedback_check-bfb-comments-before-asking.md): read a doc's bfb threads (`bfb-docs comments list <path>`) before asking the owner to rule on it (owner 2026-12-04)
- [Merge then release](feedback_merge-then-release.md): after an agent merge, cut the release in the same turn; never hold prod for a go or touch auto-promote unless asked (owner 2026-12-04)

## Feedback: Guardrails & Model Temperament
- [Guardrail mute-risk = FP × cost](feedback_guardrail_mute_risk.md): Judge a hook by FP-rate × cost-of-a-false-fire, not raw FP; a muted hook enforces nothing, the mute is the model's escape valve
- [Hooks fuzzy-by-default; hard-blocks earned](feedback_hard_gate_earned.md): Guardrails default to fuzzy+mutable; deterministic hard-blocks only for vital, near-zero-mismatch actions (commit-in-protected-repo, rm-vs-trash)
- [Fable vs Opus temperaments](feedback_fable_opus_temperaments.md): Two temperaments not a ranking: Fable intent-eager/creative, Opus literal/reliable; hold each to a floor then play to type

## Feedback: Technical
- [Node.js require cache](feedback_require_cache_clearing.md): Always clear require.cache before re-loading config in pipeline engine
- [Use uv, avoid context overflow](feedback_uv_context.md): Use uv package manager; don't load large files into context
- [Use the owner's Chrome freely](feedback_use-owner-chrome-freely.md): open what a check needs in their browser without asking; risky actions inside pages still get confirmed (owner 2026-12-08)

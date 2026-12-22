---
brief: Mechanics of the model-tier harness. guard-model-tier.sh (warn on unpinned dispatch, hard-block fable-as-sub-agent, dispatch telemetry), the logs it writes, the scheduled reviews, and the lane table for Gemini, GPT and local models.
triggers:
  - tool:guard-model-tier
  - tool:lm-gemini
  - topic:model-tier
  - topic:dispatch-telemetry
  - topic:gemini
  - topic:lane-routing
related:
  - rules/model-tier-routing.md
  - features/hook-design.md
  - features/local-models.md
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 180
---

# Model-tier harness: mechanics

The rule is [`rules/model-tier-routing.md`](../rules/model-tier-routing.md). This doc
covers how the machinery works. Design provenance:
`~/Code/local-models/.claude/output/20260707-model-tier-harness/proposal.md` (and the two
recon files beside it).

## The hook: `scripts/hooks/guard-model-tier.sh` (PreToolUse · Agent|Task)

Copied from the `guard-subagent-output.sh` shape: cheap jq over the dispatch payload, no
LLM calls. It has three behaviors, in order:

1. **Telemetry, always:** every dispatch appends
   `{ts, session_id, tool, model (null if unpinned), prompt_head}` to
   `~/.claude/logs/model-dispatch.jsonl`. This is the efficacy-review data feed.
2. **Hard block (LIFTED 2026-07-23):** `model` matching fable/mythos → `decision:block`
   unless the human-owned sentinel `~/.claude/.allow-fable-subagents` exists. It does exist,
   per the owner's "lift the fable hard-block altogether". Trash it to re-arm.
   Original rationale: that tier was priced per-token outside the subscription cap, so a
   sub-agent on it multiplied spend (user decision 2026-07-07). When the flagship was
   cap-covered Opus this did not matter, and the block keyed on pricing rather than on
   flagship-ness. **That rationale expired on 2026-08-25**, when Anthropic brought fable
   inside the subscription (owner). The sentinel stays because the owner still wants
   the lane chosen deliberately, but it no longer guards a bill. Do not cite cost
   as the reason to refuse a fable seat.
3. **Warn (muteable):** when `model` is absent, an `additionalContext` nudge cites the rule.
   Mute with `touch ~/.claude/.model-tier-off`, or `MODEL_TIER_OFF=1` for one shot.

Fires log via `warn-log.sh` (`--hook model-tier --action block|nudge`) for FP-rate audits
per `features/hook-design.md`. A mis-tier heuristic (research-verbs on opus-high, etc.) is
deliberately NOT nudging yet. Telemetry accumulates first, and the reviews below revisit it.

## The plan-time nudge: `nudge-model-plan.sh` (retired 2026-10-14, never registered; the script was removed)

This was the Phase C half. When a plan's text signaled sub-agents, workflows, large ingestion or
modality tools but carried no `Model plan:` block, it gave one `additionalContext` nudge
citing the rule. It was advisory only, never a block (a false fire costs one line, while a missing
Model Plan costs an unrouted fleet). It shared the model-tier mutes
(`.model-tier-off` / `MODEL_TIER_OFF=1`) and logged via `warn-log.sh`
(`--hook model-plan --action nudge`), folded into the same reviews. It shipped 2026-07-10 and was
verified with sandboxed-HOME pipe-tests (signal→nudge, block-present→silent,
no-signal→silent, muted→silent).

## Telemetry and reviews

| Stream | Written by | Reviewed |
|---|---|---|
| `logs/model-dispatch.jsonl` | the hook | tier-telemetry-review |
| `logs/image-reads.jsonl` | `hooks/log-image-reads.sh` (PostToolUse · Read; `est_tokens ≈ w·h/750`; mute `.no-image-read-log`) | by hand |
| `~/Code/local-models/logs/{q,see,fleet,gem}-history.jsonl` | the lm suite | lm weekly self-audit + both reviews |

Both one-shot reviews ran in July and August 2026; nothing re-reads these streams on a schedule now.

## The other lanes: Gemini, GPT and local models

They are different kinds of worker, not cheaper Claudes. Pick by the shape of the job.
The full policy, with each tool's flags, is `~/Code/local-models/docs/routing.md`.

| Lane | Give it | What it needs around it | Never give it |
|---|---|---|---|
| Gemini: `lm gemini`, `lm research`, a seat with `--provider gemini` | Breadth: a whole repo, a long document, a web lookup, a second read of a plan. Effectively unlimited | Quotes checked against the source. Split a change of thousands of lines, or it stops without an answer | Secrets, the last word on a large diff |
| GPT: `lm gpt`, a seat with `--provider gpt`, the review lane | An independent review of a plan or diff Claude wrote | One focused ask with the diff attached. It is the scarcest lane, so check the week first (`codex-gcc status`) | Bulk work, files outside the folder it starts in |
| Local: `q`, `lm fleet`, a seat with `--provider local` | Sorting, pulling fields out, counting, retrying until a test passes. Free and private, so it can run all night | A check that is not a model, and a retry or drop on failure | Judgment, or anything nothing checks |

**Handing off review rounds.** A Fable or Opus main does not clear small findings itself. It
gives the open findings to one Sonnet seat, runs `gcc-gh watch <pr>` in the background, and
reads the result once. After two rounds on the same small edge, it stops and fixes the cause.

## What each choice falls back to

| Where a model is picked | First | Then | Set in |
|---|---|---|---|
| The main agent, and every headless `claude -p` job | the model asked for | newest Opus, then newest Sonnet; never Fable. The first choice is tried again each turn | `fallbackModel` in `settings.json` |
| A Claude sub-agent | its pin | the same chain | the same setting |
| Effort of a Claude model | its own `modelSettings` row | the general `effortLevel`. A new version has no row, so the daily run names it (`model-check.py claude`) | `settings.json` |
| A review | Codex | Gemini, a Sonnet seat, Opus only when the work demands it. Each outside lane is probed first; a gated Codex is skipped | `review-lane.py pick` |
| Codex and Gemini model names in that review | the owner's `review.*` policy | `TIERS` in `review-lane.py` | policy store |
| A Gemini, GPT or local seat | its pin | none by itself: `seat run` fails and writes no output, and the parent sends a Sonnet seat | the parent |

**When a lane is down**, say so in the reply and use a Sonnet seat. Never call a model's own
binary: the `lm` wrapper carries the limits, logs and session names.

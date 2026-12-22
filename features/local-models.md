---
brief: Local-model CLI suite on this Mac. q (quick LLM) · see (vision: --ui/--ocr/--crop; **see diff A B** = the $0 fabrication-proof imitation-fidelity lane behind /vis-compare) · ui-verify (UI claim gate) · review (code) + findings-gate (fail-closed trust layer) · fleet (judged fan-out) · index (repo symbols) · gemini (huge-context lane) · imagine (image gen; seed-locked refine drives the convergence loop) · asset-verify (derived icon rungs) · hear (speech to text, dictation by key, forms and Frontdesk by voice) · studio (image kit) · warm (leases); local tools offline; Gemini, GPT and web lanes connected
triggers:
  - tool:lm
  - tool:q
  - tool:imagine
  - tool:warm
  - tool:see
  - tool:review
  - tool:ui-verify
  - topic:open-model-audit
  - topic:vision
  - topic:ocr
  - topic:local-models
  - topic:ollama
  - topic:image-generation
  - topic:accessibility-tree
  - topic:visual-regression
  - topic:image-comparison
  - topic:speech-to-text
  - topic:transcription
  - topic:dictation
  - phrase:"does it match"
  - phrase:"compare these images"
  - phrase:"recreate this UI"
related: [features/model-tier-harness.md]
tier: 2
category: features
updated: 2026-12-23
stale_after_days: 90
---

# local-models: the local LLM + vision + image-gen suite

A toolkit at `~/Code/local-models` with local inference on this Mac (M5 Pro, 64 GB)
and a separate connected Gemini lane alongside Claude. Two hard rules apply: **no idle penalty** (nothing resident unless pinned or leased)
and **trust = a passing gate, never model confidence**. Everything is a bare command on PATH.
**Before using any of it, run `lm --capabilities --json`.** It answers in about 50 ms with no model
call and lists every job: command template, inputs, output shape, exit codes, cost, whether it
leaves the Mac, and side effects. `lm --capabilities <job>` narrows it to one job. When you know
what you want but not the command, `lm how "<request>" --json` returns `{command, job, why,
alternatives}` and runs nothing. With `--json`, every error carries `remedy` (one sentence) and
`next` (a safe runnable command, or null). History views default to the calling terminal, so an
agent with no tty passes `--all` or sets `LM_ALL=1`.

For current state read `~/Code/local-models/docs/STATE.md`. `docs/CAPABILITIES.md` is the full
menu with examples.

## Commands (all on PATH, all have `-h`)

| Command | What | Agent-relevant notes |
|---|---|---|
| `q "..."` | quick local answer | intents: `cmd`/`title`/`commit`/`review`… · `--json` envelope · `--format SCHEMA` = constrained decoding → parsed `.data` · `--ctx -` pipes a context doc · `--big`/`--code` tiers · temp 0 |
| `see <img> [q]` | local vision, four lanes | `--ui` = sectioned UI inventory (big tier; `--ui --json` = best-effort `.data` on the default MLX path) · `--ocr` = EXACT text via Apple Vision (no model, ~300ms) · plain = structural read/grounded answer (good-but-verify strings) · `--crop WxH+X+Y`/`--region top…center` composes with all lanes (small crops read near-perfectly) · `--menubar` = capture+read the live top strip · **`--mlx` / `-m mlx:<repo>` = high-accuracy UI-structure read via Qwen3-VL-8B (mlx-vlm, outside ollama). It reads which control is selected plus exact counts, badges and states, tied the 17GB gemma4:26b at ~6GB, and scored 5/5 on UI fixtures 2026-09-11. Reach for it when a plain `--ui` read gets a state wrong** · every read lands in `outputs/see/<ts>-…/` (`see open -1`, `see more "q"`, `see note "…"`) |
| `lm ui-verify` | the $0 UI claim gate | `<img> "claim"…` judges against a `--ui --json` inventory; `--app <Name> "claim"…` judges against the LIVE accessibility tree (`ax`, exact, cites AX identifiers) · pass/fail/unsure, unsure never passes, exit 0 only when all pass · `--json` for agents |
| `review <pr#\|file\|dir>` | local code review (probe-gated qwen3.6) | `review 214 --full` = whole files via API, no checkout · `--findings` = schema-constrained objects · first-pass triage, the primary session verifies the findings |
| `lm fleet <intent> <files…>` | batch fan-out | concurrency-capped; default checks valid nonempty envelopes only, `--judge` adds a caller-owned content check; run records in `outputs/fleet/` · `-m sweep` is a candidate for low-judgment volume work only after a task-specific sample or gate qualifies it |
| `lm index [find X]` | repo symbol map | "where is X" without a model call; live staleness check |
| `lm gemini` | connected broad-context sweep lane (run `lm gemini -h` for the current default) | `ingest <files>` / `ingest-repo [dir]` (repomix-packed, artifact-ignoring) / `ask "q"` per-project sessions · read-only posture · structured `gemini_unavailable` fallback: FLAG it, fall back to claude/lm · sessions self-heal when gemini's chat store is cleaned |
| `see diff A B` | **"does B faithfully imitate A?"**, the compare lane | `$0` deterministic evidence pack (text/colour/hash/shape) that **cannot fabricate** a difference · `--no-read` = evidence only, ~1s (the loop default) · `--only E5 --grid 32` = slice rerun · feeds the `/vis-compare` judge |
| `imagine "..."` | local image gen (mflux) | `redo/vary/refine N` · `--enhance` · `critique IMG` · TTY-gated auto-open · **`refine N` is SEED-LOCKED**, the only way to converge on a reference (see the loop below) · **`flux2` (FLUX.2 klein) = default, 10 to 20 s**; `qwen` and `schnell` are named but not on disk · refuses to run on a half-downloaded model (fail-fast preflight, since a partial cache silently re-enters a 22GB fetch and looks like a slow render) |
| `lib/asset-verify.py` | are the derived asset rungs as good as their size allows? | `<source> <rung...>` judges each rung against a best-achievable resample AT ITS OWN SIZE (not the source), so "a 30px icon can't hold every edge" is not counted against it. Exit 1 on any flagged rung |
| `lib/findings-gate.py` | the $0 review pre-gate's trust layer | `review --findings --json -m small \| … \| findings-gate.py --root <repo>` drops any finding whose file:line does not exist. **Fail-CLOSED** (absolute paths and `..` escapes are rejected). Survivors are OPINIONS to triage, never verdicts |
| `lib/e8-dom.py` | exact CSS on a live web surface | run `lib/e8-extract.js` in any browser driver (Playwright/CDP MCP) and feed both captures in. The judge reads exact hexes and padding instead of estimating from pixels |
| `warm on\|off [tier] [ttl]` | residency: forever-pin (small) or bounded lease (big tiers) | leases self-heal; `warm off all` sweeps; agents don't toggle unasked, but fleet and opencode lease automatically |
| `lm guard` | what the open models did, and where they may not go | every open model lm starts runs in a macOS sandbox whose only way out is a logging proxy with a blocklist · `lm guard` = what is worth a look, `show RUN`, `scan` for older opencode sessions, `block`/`allow HOST` · a guarded session cannot open links, drive other apps or start a browser, so test pages from a cloud session · start opencode as `lm opencode`, since a bare `opencode` is not covered · guide `docs/guard.md` |
| `lm cache` / `lm download` / `lm browse` | model files on disk, downloads, finding models online | all take `--json` · `cache clear` and `download stop` delete for good and need `--yes` with no terminal; `cache keep NAME` protects a model from a bare `clear` |
| `lm hear <recording>` | speech to text on this Mac | words in seconds; `--speakers` for who said what · `--context "A, B"` spells names · `call` = transcript and a digest that cites times · `check` = two unrelated models and where they differ, so use it before quoting anyone · `meeting build` = a Meet recording with names on the speakers, read by `/meeting` · `--json` · `warm on hear` keeps the model loaded |
| `lm hear key` · `desk` · `form` · `names` | dictation, and what it feeds | `key` = the owner's dictation app (hold fn, talk, words are typed) · `desk` = Frontdesk drafts from speech · `form --fields F` = values for a form's fields, never passwords, never submits · `names` = names it listens for · changing the app: read `~/Code/local-models/dictation/AGENTS.md` and `features/mac-app-dictation.md` first · recordings of the owner stay on this Mac |
| `see page URL` · `see video FILE` | faults in a rendered page, and stalls or jumps in a recording | no model, so exact and free · run `see page` on any page you built; it says nothing about taste |
| `lm studio` | the image kit: make, rework and check images | checks each picture against its request · guide `imagine-kit/AGENTS.md` |
| `lm research "q"` · `lm gpt "..."` | cited answers from named sources · a second opinion through Codex, read-only | both leave the Mac |
| `lm opencode` · `lm agent` · `lm eval` | an open model that edits files · a read-only one with limits and a check · a coding exam for a local model | `lm eval` takes hours, so say so first · `docs/opencode.md` |
| `lm net` | other devices using this Mac's models, and this Mac using theirs | Tailscale only; each device needs the owner's approval |
| `lm settings` | the owner's standing choices for every tool | read a value before assuming a default; change one only when asked |
| `lm` / `status` / `doctor` / `timeline` | front door, health, merged history | `~/Code/local-models/scripts/verify.sh` = the smoke battery (83 checks, 10 to 20 minutes); run after any change · adding or changing a tool: `docs/test-guide.md` |

## The imitation-fidelity stack (2026-07-13): reach for this when B is a REBUILD of A

Three layers with strict roles: **scripts measure, models judge, the ledger tracks.** Use it
for a UI recreation, an icon/logo/theme comparison, a visual regression, or an imagegen
convergence run.

| Layer | What | Entry point |
|---|---|---|
| **L1 evidence** | $0, deterministic, fabrication-proof | `see diff A B --json` |
| **L2 judgment** | Claude reads the pixels + your taste `policy.md` → looks-worse / neutral / improvement / not-worth-chasing (never a raw score) | `/vis-compare A B` |
| **L3 loop** | fix → re-render → re-compare, tracking fixed / persisting / regressed until it converges or stalls | `/vis-compare --loop A B` |

**The one rule that will bite you (binding, `policy.md` v4):** in a loop, **read progress
from the LEDGER, never from the scores.** Region and pixel metrics saturate the moment
composition moves. A live round fixed 3 of 5 divergences while grid-delta *rose* 93.8% →
100%. A loop that stops on "the scores plateaued" quits exactly when it is working.
`lib/vis-ledger.py` states progress in-band so you cannot misread it.

**Imagegen convergence:** `imagine` (10 to 20 s) → `see diff --no-read` → judge at nudged
moments → `lm imagine refine N "<the verdict's fix_hints>"` (**seed-locked**; a fresh roll
makes every divergence read as new and destroys the ledger's meaning) → repeat. Proven live:
one refine fixed 3 of 5 divergences. Design: `~/Code/local-models/docs/10-visual-compare-design.md` §11.

## Integration surface for agents

- **Histories are the API:** `logs/{q,see,fleet,gem}-history.jsonl` + `outputs/imagine-history.jsonl`
  record every run (successes AND failures), and `lm timeline` merges them. A weekly self-audit mines
  the failures (`~/Code/local-models/scripts/self-audit.sh`, Sun 11:00).
- **The UI-reading trio** (pick per case): the **AX tree** (`ax` / `ui-verify --app`) for running native
  apps is exact and semantic. **`see --ui`** works on any pixels and is structured but good-but-verify.
  **`see --ocr`** is the exactness lane for verbatim text. gcc consumers already wired:
  `/ui-gripe` (confusion diagnosis), `/designer-reviewer`, `/web-design`.
- **Server:** self-hosted `ollama serve` on `127.0.0.1:11434` (LaunchAgent, `KEEP_ALIVE=0`,
  `MAX_LOADED_MODELS=2`). `keep_alive` is **last-writer-wins per request**, so direct API callers
  must honor the residency contract (`bin/_lib.sh: ollama_resident`) or they evict warm pins.
- **Constrained decoding everywhere:** `q --format` / `see --ui --json` / `review --findings` /
  `ui-verify` all return schema-valid parsed `.data`. Build gates on those, not on prose parsing.
- **Trust boundaries (measured):** local vision made zero fabrications on enumerables but is weak on
  aesthetics, so use it as a verifier seat, never a critic. The local coder qwen3.6 is probe-gated 9/9 and finished a
  16-step codebase exercise under a pytest judge, so it is fine for judged batch work. Synthesis and
  final calls stay with cloud Claude. User doctrine: images are ephemeral, so parse-now beats
  recall, and capability-per-workflow beats throughput.
- **Routing verdict (2026-07-13, measured on a REAL task):** the local coder re-implemented an
  actual shipped change (E1 numeric deltas) in a pre-change worktree under the battery judge,
  with **33/33 green, first round, 35s**, including a requirement stated only in prose. So the
  **scoped-worker-under-a-mechanical-judge seat CLEARS the efficacy bar**. Route a unit local
  when (a) it is scoped to named functions or files, (b) a mechanical judge exists BEFORE dispatch,
  and (c) the orchestrator applies and judges. The **autonomous tier is NOT evidenced**: decomposition,
  fixture authorship and repo navigation all came from cloud Claude. Experiment and repeatable
  harness: `~/Code/local-models/.claude/output/20260713-fleet-code-task/experiment.md`.
- **Archival (built, tested, not adopted):** a full local RAG lane (`lm rag`, unadvertised),
  swim-tested 12/13 with 0 fabrications over the gcc docs. Rebuild it in about 20s if ever needed
  (`.claude/output/20260710-rag-swim-test/report.md`).

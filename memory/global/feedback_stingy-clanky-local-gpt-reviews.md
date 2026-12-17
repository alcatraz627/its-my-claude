---
name: stingy-clanky-local-gpt-reviews
description: Keep Clanky reviews few; review locally with GPT astra (broad or complex changes) or GPT sol (cheaper); finish and test everything locally first, then one GPT astra adversarial review
metadata:
  type: feedback
---

Be stingy with Clanky PR reviews. Do not start one per push or per fix round. Local reviews go to Codex seats: **GPT astra** for changes of large breadth or complexity, **GPT sol** as the cheaper reviewer for smaller ones. Finish all the owner's feedback and test it locally and thoroughly first; only once everything is done, run one GPT astra `/adversarial-review`.

**Why:** owner, 2026-12-07, mid UI round on winhere-pim #125 and versable-builder #23: "Limit the number of clanky reviews you do, use gpt astra for local reviews of large breadth or complexity, and gpt sol as a cheaper review agent, lets be a bit stingy with clanky's reviews, we need to finish all our work as per all feedback first and test it locally thoroughly. Once ALL is done, do call a gpt astra /adversarial-review".

**How to apply:** do not run `gcc-gh review <pr> start` after each push. Pick the lane with `review-lane.py` and steer it to astra or sol by size. Keep the adversarial review for the end of the whole batch, not each slice. This narrows [[clanky-local-trigger]] and [[internal-pr-merge-call]] (re-running a stalled Clanky review): those still apply, but only when a Clanky round is actually due.

**Update, owner, 2026-12-17:** "no more opus reviewers, use sonnet or sol high for reviews". A local review seat is Sonnet or Codex sol at high effort, whatever the size. Never Opus, also when the Codex week is past its limit: use Sonnet then. An astra pass needs the owner to name it.

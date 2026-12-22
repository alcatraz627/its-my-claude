"""What Claude models cost at list price: the one table every tool here reads.

Dollars per million tokens, from https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-22).
Sessions run on a subscription, so these say what the same tokens would cost on the API, not a bill.
After an edit, run `usage-stats.py rates --tsv > scripts/statusline/model-rates.tsv`; its test fails until you do.
"""
import re

# model: (input, output, cached read). A cache write is 1.25 times input for five minutes and 2 times for an hour.
RATES = {
    "claude-fable-5-2":  (8.0, 40.0, 0.20),
    "claude-fable-5-1":  (10.0, 50.0, 0.25),
    "claude-fable-5":    (10.0, 50.0, 1.0),
    "claude-opus-5-6":   (4.0, 20.0, 0.20),
    "claude-opus-5-5":   (4.0, 20.0, 0.20),
    "claude-opus-5":     (5.0, 25.0, 0.50),
    "claude-opus-4-8":   (5.0, 25.0, 0.50),
    "claude-opus-4-7":   (5.0, 25.0, 0.50),
    "claude-opus-4-6":   (5.0, 25.0, 0.50),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5":   (2.0, 10.0, 0.20),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-sonnet-4-5": (3.0, 15.0, 0.30),
    "claude-haiku-4-5":  (1.0, 5.0, 0.10),
    "<synthetic>":       (0.0, 0.0, 0.0),
}
# Priced by the size of each prompt: (longest prompt at the lower price, lower rates, higher rates).
TIERED = {"claude-haiku-5-5": (100_000, (0.10, 0.50, 0.01), (0.50, 2.50, 0.05))}
# What a bare family name means today.
NEWEST = {"fable": "claude-fable-5-2", "opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}


def rates(model, prompt=None):
    """(input, output, cached read) for a model id or family name. None when there is no price to give: an
    unknown model, or one priced by prompt size when the size is not known."""
    m = NEWEST.get(model or "", model or "")
    m = re.sub(r"(-\d{8}|\[1m\])+$", "", m)
    if m in TIERED:
        if prompt is None:
            return None
        most, low, high = TIERED[m]
        return low if prompt <= most else high
    return RATES.get(m)


def cost(model, u):
    """Dollars for one reply, from the usage in its transcript row. None when the model has no price."""
    fresh, read = u.get("input_tokens") or 0, u.get("cache_read_input_tokens") or 0
    split = u.get("cache_creation")
    write = u.get("cache_creation_input_tokens") or 0
    # Older rows give no split; Claude Code writes its cache for an hour.
    hour = min(write, split.get("ephemeral_1h_input_tokens") or 0) if split else write
    r = rates(model, fresh + read + write)
    if r is None:
        return None
    return ((fresh + 1.25 * (write - hour) + 2 * hour) * r[0] + (u.get("output_tokens") or 0) * r[1] + read * r[2]) / 1e6

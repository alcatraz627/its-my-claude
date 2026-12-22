"""Checks that usage-stats.py's RATES table, its `rates --tsv` output and the
statusline's model-rates.tsv all say the same thing.

Run: python3 ~/.claude/scripts/usage-stats.test.py
"""
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "zrecover"))
from testlib import expect, finish  # noqa: E402

SCRIPT = os.path.join(HERE, "usage-stats.py")
TSV_FILE = os.path.join(HERE, "statusline", "model-rates.tsv")

spec = importlib.util.spec_from_file_location("usage_stats", SCRIPT)
us = importlib.util.module_from_spec(spec)
spec.loader.exec_module(us)


def parse(text):
    rows = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            return None
        rows[parts[0]] = (float(parts[1]), float(parts[2]))
    return rows


r = subprocess.run([sys.executable, SCRIPT, "rates", "--tsv"], capture_output=True, text=True)
expect("rates --tsv exits 0", r.returncode == 0)
cmd_rows = parse(r.stdout)
expect("rates --tsv prints model<TAB>input<TAB>output on every line", cmd_rows is not None and len(cmd_rows) > 0)
expect("rates --tsv matches RATES exactly", cmd_rows == {k: v[:2] for k, v in us.RATES.items()})

file_rows = parse(open(TSV_FILE).read()) if os.path.exists(TSV_FILE) else None
expect("model-rates.tsv exists and is well formed", file_rows is not None)
expect("model-rates.tsv matches RATES (regenerate: usage-stats.py rates --tsv > scripts/statusline/model-rates.tsv)",
       file_rows == {k: v[:2] for k, v in us.RATES.items()})

# Prices checked against https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-22.
for model, want in [("claude-opus-5", (5.0, 25.0, 0.5)), ("claude-opus-5-6", (4.0, 20.0, 0.2)),
                    ("claude-sonnet-5", (2.0, 10.0, 0.2)), ("claude-sonnet-5-6", (2.0, 10.0, 0.1)),
                    ("claude-fable-5-1", (10.0, 50.0, 0.25)), ("claude-fable-5-2", (8.0, 40.0, 0.2))]:
    expect("priced: %s" % model, us.rate_for(model + "-20261001", True) == want)
expect("Haiku 5.5 is tiered by prompt size, so it stays unpriced rather than guessed",
       us.rate_for("claude-haiku-5-5", True) is None)
expect("a model newer than the table is unpriced, never priced as an older one", us.rate_for("claude-opus-5-9", True) is None)
# One session by hand on Opus 5.6: 1M fresh, 2M cached reads, 1M written for an hour, 100k out = 4 + 0.4 + 8 + 2.
hand = us.turn_cost((1e6, 1e5, 2e6, 0, 1e6), us.rate_for("claude-opus-5-6", True))
row = {"input_tokens": 1e6, "output_tokens": 1e5, "cache_read_input_tokens": 2e6, "cache_creation_input_tokens": 1e6,
       "cache_creation": {"ephemeral_1h_input_tokens": 1e6}}
expect("a session priced by hand matches both ways of pricing it", (round(hand, 6), round(us.prices.cost("claude-opus-5-6", row), 6)) == (14.4, 14.4))
small, big = ({"input_tokens": n, "output_tokens": 1e6} for n in (100_000, 100_001))
expect("Haiku 5.5 changes price with the size of the prompt",
       (round(us.prices.cost("claude-haiku-5-5", small), 3), round(us.prices.cost("claude-haiku-5-5", big), 3)) == (0.51, 2.55))
finish()

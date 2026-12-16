"""What a Claude reply costs at list price, from the token counts in its transcript row."""

# Dollars per million tokens at list price: input, output, cached read. A cache write is 1.25 times input
# for five minutes and 2 times for an hour. A model missing here is counted and never priced at zero.
PRICE = {"claude-opus-5-5": (4, 20, .2), "claude-opus-5": (5, 25, .5), "claude-sonnet-5-5": (2, 10, .2), "claude-sonnet-5": (2, 10, .2),
         "claude-fable-5-2": (10, 50, .25), "claude-fable-5-1": (10, 50, .25), "claude-haiku-5-5": (1, 5, .1), "claude-haiku-4-5": (1, 5, .1)}


def price(model, u):
    p = PRICE.get(model)
    if not p:
        return None
    write = u.get("cache_creation_input_tokens") or 0
    hour = min(write, (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
    return (((u.get("input_tokens") or 0) + 1.25 * (write - hour) + 2 * hour) * p[0]
            + (u.get("output_tokens") or 0) * p[1] + (u.get("cache_read_input_tokens") or 0) * p[2]) / 1e6

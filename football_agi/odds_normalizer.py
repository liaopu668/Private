"""Convert decimal odds to overround-adjusted implied probabilities."""
from typing import Iterable


def normalize_decimal_odds(odds: Iterable[float]) -> dict:
    values = tuple(float(x) for x in odds)
    if len(values) < 2 or any(x <= 1.0 for x in values):
        raise ValueError("provide at least two decimal odds, each > 1.0")
    raw = tuple(1.0 / x for x in values)
    overround = sum(raw) - 1.0
    probs = tuple(x / sum(raw) for x in raw)
    return {"raw_implied": raw, "probabilities": probs, "overround": overround}


def market_edge(model_prob: float, market_prob: float) -> float:
    if not 0 <= model_prob <= 1 or not 0 <= market_prob <= 1:
        raise ValueError("probabilities must be in [0, 1]")
    return model_prob - market_prob

"""Probability ensemble with explicit, validated blend weight."""
def blend_probabilities(model_probs, market_probs, model_weight=0.5):
    if not 0.0 <= model_weight <= 1.0:
        raise ValueError("model_weight must be in [0, 1]")
    if len(model_probs) != len(market_probs) or not model_probs:
        raise ValueError("probability vectors must have equal non-zero length")
    for row in (model_probs, market_probs):
        if any(p < 0 or p > 1 for p in row) or abs(sum(row) - 1.0) > 1e-6:
            raise ValueError("each probability vector must be normalized")
    mixed = [model_weight * m + (1.0 - model_weight) * market
             for m, market in zip(model_probs, market_probs)]
    z = sum(mixed)
    return tuple(p / z for p in mixed)

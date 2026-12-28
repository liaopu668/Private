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



def fit_model_market_weight(model_probabilities, market_probabilities, actual,
                            min_samples=30):
    """Select blend weight on validation rows only; never pass final test rows."""
    from scipy.optimize import minimize_scalar
    from .metrics import log_loss
    if not (len(model_probabilities) == len(market_probabilities) == len(actual)):
        raise ValueError("validation arrays must have equal lengths")
    if len(actual) < min_samples:
        raise ValueError(f"at least {min_samples} validation rows are required")
    for m, market in zip(model_probabilities, market_probabilities):
        if len(m) != len(market) or not m:
            raise ValueError("probability vectors must have equal non-zero length")
        for row in (m, market):
            if any(p < 0 or p > 1 for p in row) or abs(sum(row)-1.0) > 1e-6:
                raise ValueError("probability vectors must be normalized")
    def objective(weight):
        blended = [blend_probabilities(m, market, float(weight))
                   for m, market in zip(model_probabilities, market_probabilities)]
        return log_loss(blended, actual)
    result = minimize_scalar(objective, bounds=(0.0, 1.0), method="bounded",
                             options={"xatol": 1e-4})
    if not result.success:
        raise RuntimeError(f"blend-weight fit failed: {result.message}")
    candidates = [(0.0, objective(0.0)), (float(result.x), float(result.fun)),
                  (1.0, objective(1.0))]
    weight, score = min(candidates, key=lambda item: item[1])
    return {"model_weight": weight, "validation_log_loss": score,
            "validation_samples": len(actual)}

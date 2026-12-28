"""V78 historical validation for falsifiable binary hypotheses."""
from math import log


def evaluate_hypothesis_predictions(predictions, outcomes, epsilon=1e-15):
    """Join by (match_id, hypothesis_id); prediction probability is P(hypothesis true)."""
    if not 0 < epsilon < 0.5:
        raise ValueError("epsilon must be in (0, 0.5)")
    pred_map = {}
    for row in predictions:
        key = (row["match_id"], row["hypothesis_id"])
        if key in pred_map:
            raise ValueError("duplicate hypothesis prediction key")
        p = float(row["probability_true"])
        if not 0 <= p <= 1:
            raise ValueError("probability_true must be in [0, 1]")
        pred_map[key] = p
    outcome_map = {}
    for row in outcomes:
        key = (row["match_id"], row["hypothesis_id"])
        if key in outcome_map:
            raise ValueError("duplicate hypothesis outcome key")
        if row["outcome_true"] not in (True, False, 0, 1):
            raise ValueError("outcome_true must be boolean")
        outcome_map[key] = int(row["outcome_true"])
    if set(pred_map) != set(outcome_map):
        raise ValueError("predictions and outcomes must have identical keys")
    if not pred_map:
        raise ValueError("at least one paired observation is required")
    brier, logloss, correct = [], [], 0
    for key, p in pred_map.items():
        y = outcome_map[key]
        brier.append((p-y)**2)
        q = min(max(p, epsilon), 1-epsilon)
        logloss.append(-(y*log(q)+(1-y)*log(1-q)))
        correct += int((p >= 0.5) == bool(y))
    n = len(pred_map)
    return {"n": n, "brier_score": sum(brier)/n,
            "log_loss": sum(logloss)/n, "accuracy_at_0_5": correct/n,
            "scope": "hypothesis_truth_prediction_not_match_outcome",
            "causal_claim": False}

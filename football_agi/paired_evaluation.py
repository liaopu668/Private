"""V80 paired out-of-sample comparison of probabilistic forecasts."""
from math import log


def _metrics(rows, epsilon):
    n = len(rows)
    if not n:
        raise ValueError("no paired predictions")
    brier, logloss, correct = [], [], 0
    for row in rows:
        probs, outcome = row["probabilities"], row["outcome"]
        if len(probs) != 3 or any(not 0 <= p <= 1 for p in probs):
            raise ValueError("each prediction needs three valid probabilities")
        if abs(sum(probs)-1) > 1e-8 or outcome not in (0, 1, 2):
            raise ValueError("probabilities must sum to one and outcome must be 0, 1 or 2")
        brier.append(sum((p-int(i == outcome))**2 for i,p in enumerate(probs)))
        logloss.append(-log(max(probs[outcome], epsilon)))
        correct += int(max(range(3), key=lambda i: probs[i]) == outcome)
    return {"n": n, "multiclass_brier": sum(brier)/n,
            "log_loss": sum(logloss)/n, "accuracy": correct/n}


def compare_paired_predictions(baseline, candidate, outcomes, epsilon=1e-15):
    """Candidate must be a separately generated forecast, not an LLM narrative."""
    outcome_map = {x["match_id"]: x["outcome"] for x in outcomes}
    if len(outcome_map) != len(outcomes):
        raise ValueError("duplicate outcome match_id")
    def index(rows):
        result = {}
        for row in rows:
            mid = row["match_id"]
            if mid in result:
                raise ValueError("duplicate prediction match_id")
            result[mid] = row["probabilities"]
        return result
    base, cand = index(baseline), index(candidate)
    if set(base) != set(cand) or set(base) != set(outcome_map):
        raise ValueError("baseline, candidate and outcomes must cover identical matches")
    rows_b = [{"probabilities": base[k], "outcome": outcome_map[k]} for k in sorted(base)]
    rows_c = [{"probabilities": cand[k], "outcome": outcome_map[k]} for k in sorted(cand)]
    mb, mc = _metrics(rows_b, epsilon), _metrics(rows_c, epsilon)
    return {"baseline": mb, "candidate": mc,
            "candidate_minus_baseline": {
                "multiclass_brier": mc["multiclass_brier"]-mb["multiclass_brier"],
                "log_loss": mc["log_loss"]-mb["log_loss"],
                "accuracy": mc["accuracy"]-mb["accuracy"],
            },
            "interpretation": "negative_brier_or_log_loss_is_better; positive_accuracy_is_better",
            "roi_or_profitability_claimed": False}

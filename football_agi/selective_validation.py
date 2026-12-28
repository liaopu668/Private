"""V81 fit abstention thresholds on validation data only; never alter probabilities."""
from math import log


def _loss(row, epsilon=1e-15):
    p, y = row["probabilities"], row["outcome"]
    if len(p) != 3 or any(not 0 <= x <= 1 for x in p) or abs(sum(p)-1) > 1e-8:
        raise ValueError("invalid 1X2 probabilities")
    if y not in (0, 1, 2):
        raise ValueError("outcome must be 0, 1 or 2")
    return -log(max(p[y], epsilon))


def fit_abstention_threshold(validation_rows, min_coverage=0.5):
    if not validation_rows or not 0 < min_coverage <= 1:
        raise ValueError("validation rows and min_coverage in (0,1] required")
    ids = [x["match_id"] for x in validation_rows]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate match_id")
    prepared = []
    for row in validation_rows:
        loss = _loss(row)
        confidence = float(row["confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be in [0,1]")
        prepared.append((confidence, loss))
    thresholds = sorted({0.0, *[x[0] for x in prepared]})
    candidates = []
    for threshold in thresholds:
        accepted = [loss for confidence, loss in prepared if confidence >= threshold]
        coverage = len(accepted)/len(prepared)
        if coverage + 1e-12 >= min_coverage:
            candidates.append((sum(accepted)/len(accepted), -coverage, threshold, coverage))
    if not candidates:
        raise ValueError("no threshold satisfies min_coverage")
    loss, neg_cov, threshold, coverage = min(candidates)
    return {"threshold": threshold, "validation_coverage": coverage,
            "validation_log_loss_on_accepted": loss,
            "minimum_coverage": min_coverage,
            "fitted_on": "validation_only",
            "probabilities_modified": False}


def apply_abstention_threshold(rows, policy):
    threshold = float(policy["threshold"])
    return [{"match_id": row["match_id"],
             "status": "reviewable" if float(row["confidence"]) >= threshold else "abstain",
             "probabilities": list(row["probabilities"])}
            for row in rows]

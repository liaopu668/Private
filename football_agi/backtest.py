"""Leakage-aware chronological evaluation helpers."""
from .metrics import accuracy, log_loss, multiclass_brier


def walk_forward(records, min_train_size, predict_fn):
    """Expanding-window evaluation; callback sees only earlier labelled rows and target features."""
    ordered = sorted(records, key=lambda r: r["kickoff_utc"])
    if min_train_size < 1 or len(ordered) <= min_train_size:
        raise ValueError("need more records than min_train_size")
    out = []
    for i in range(min_train_size, len(ordered)):
        history = tuple(ordered[:i])
        target = ordered[i]
        p = tuple(predict_fn(history, target["features"]))
        if len(p) < 2 or abs(sum(p) - 1) > 1e-6 or any(x < 0 for x in p):
            raise ValueError("predict_fn must return normalized probabilities")
        out.append({"kickoff_utc": target["kickoff_utc"], "probabilities": p, "actual": target["actual"]})
    probs = [r["probabilities"] for r in out]
    actual = [r["actual"] for r in out]
    predicted = [max(range(len(p)), key=p.__getitem__) for p in probs]
    return {"n": len(out), "accuracy": accuracy(predicted, actual),
            "log_loss": log_loss(probs, actual), "brier": multiclass_brier(probs, actual),
            "predictions": out}

"""Probability forecast evaluation metrics."""
import math


def accuracy(predicted, actual):
    if not actual: raise ValueError("actual cannot be empty")
    if len(predicted) != len(actual): raise ValueError("length mismatch")
    return sum(p == y for p, y in zip(predicted, actual)) / len(actual)


def log_loss(probabilities, actual, eps=1e-15):
    if len(probabilities) != len(actual) or not actual: raise ValueError("invalid input lengths")
    losses = []
    for row, y in zip(probabilities, actual):
        if y < 0 or y >= len(row): raise ValueError("class index out of range")
        if abs(sum(row) - 1) > 1e-6: raise ValueError("each probability row must sum to 1")
        losses.append(-math.log(max(eps, min(1.0, row[y]))))
    return sum(losses) / len(losses)


def multiclass_brier(probabilities, actual):
    if len(probabilities) != len(actual) or not actual: raise ValueError("invalid input lengths")
    total = 0.0
    for row, y in zip(probabilities, actual):
        if y < 0 or y >= len(row): raise ValueError("class index out of range")
        total += sum((p - (1.0 if i == y else 0.0)) ** 2 for i, p in enumerate(row))
    return total / len(actual)



def expected_calibration_error(probabilities, actual, bins=10):
    """Top-label ECE with equal-width confidence bins."""
    if len(probabilities) != len(actual) or not actual:
        raise ValueError("invalid input lengths")
    if bins < 2:
        raise ValueError("bins must be at least 2")
    total_error = 0.0
    n = len(actual)
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        bucket = []
        for row, y in zip(probabilities, actual):
            if not row or y < 0 or y >= len(row):
                raise ValueError("invalid probability row or target")
            if abs(sum(row) - 1.0) > 1e-6 or any(p < 0 or p > 1 for p in row):
                raise ValueError("probability rows must be normalized")
            confidence = max(row)
            if lo <= confidence < hi or (b == bins - 1 and confidence == 1.0):
                bucket.append((confidence, int(row.index(confidence) == y)))
        if bucket:
            avg_conf = sum(x[0] for x in bucket) / len(bucket)
            avg_acc = sum(x[1] for x in bucket) / len(bucket)
            total_error += len(bucket) / n * abs(avg_conf - avg_acc)
    return total_error


def scoreline_topk_accuracy(score_matrices, actual_scores, k=3):
    """Fraction of actual scorelines included in each forecast matrix's top-k."""
    if len(score_matrices) != len(actual_scores) or not actual_scores:
        raise ValueError("invalid input lengths")
    if k < 1:
        raise ValueError("k must be positive")
    hits = 0
    for matrix, actual in zip(score_matrices, actual_scores):
        ranked = sorted(((h, a) for h, row in enumerate(matrix)
                         for a, _ in enumerate(row)),
                        key=lambda pair: matrix[pair[0]][pair[1]], reverse=True)[:k]
        hits += tuple(actual) in ranked
    return hits / len(actual_scores)

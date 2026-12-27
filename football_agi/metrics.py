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

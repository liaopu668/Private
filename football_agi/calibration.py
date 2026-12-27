"""Probability calibration transform; fitting must use a held-out validation window."""
import math


def temperature_scale(probabilities, temperature=1.0):
    if temperature <= 0: raise ValueError("temperature must be positive")
    if not probabilities or any(p < 0 for p in probabilities): raise ValueError("invalid probabilities")
    if abs(sum(probabilities) - 1) > 1e-6: raise ValueError("probabilities must sum to 1")
    logits = [math.log(max(p, 1e-15)) / temperature for p in probabilities]
    peak = max(logits)
    exps = [math.exp(x - peak) for x in logits]
    z = sum(exps)
    return tuple(x / z for x in exps)

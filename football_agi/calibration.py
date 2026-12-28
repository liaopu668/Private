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



def fit_temperature(probabilities, actual, min_samples=20):
    """Fit scalar temperature on a validation set by minimizing multiclass log loss."""
    from scipy.optimize import minimize_scalar
    if len(probabilities) != len(actual) or len(actual) < min_samples:
        raise ValueError(f"at least {min_samples} aligned validation rows are required")
    for row, y in zip(probabilities, actual):
        if not row or y < 0 or y >= len(row) or any(p < 0 for p in row):
            raise ValueError("invalid validation probabilities or target")
        if abs(sum(row) - 1.0) > 1e-6:
            raise ValueError("probability rows must sum to 1")
    def loss(log_temperature):
        t = math.exp(log_temperature)
        total = 0.0
        for row, y in zip(probabilities, actual):
            scaled = temperature_scale(row, t)
            total -= math.log(max(1e-15, scaled[y]))
        return total / len(actual)
    result = minimize_scalar(loss, bounds=(-2.0, 2.0), method="bounded",
                             options={"xatol": 1e-5})
    if not result.success:
        raise RuntimeError(f"temperature fit failed: {result.message}")
    return {"temperature": math.exp(float(result.x)),
            "validation_log_loss": float(result.fun),
            "validation_samples": len(actual)}

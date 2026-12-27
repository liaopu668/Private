"""Monte Carlo scoreline sampling from a normalized score matrix."""
import random


def simulate_scorelines(matrix, n=100000, seed=None):
    if n < 1:
        raise ValueError("n must be positive")
    flat = [(h, a, p) for h, row in enumerate(matrix) for a, p in enumerate(row)]
    total = sum(x[2] for x in flat)
    if total <= 0 or any(x[2] < 0 for x in flat):
        raise ValueError("invalid score matrix")
    rng = random.Random(seed)
    outcomes = [(h, a) for h, a, _ in flat]
    weights = [p / total for _, _, p in flat]
    samples = rng.choices(outcomes, weights=weights, k=n)
    tally = {}
    for score in samples:
        tally[score] = tally.get(score, 0) + 1
    return {
        "n": n,
        "home_win": sum(c for (h, a), c in tally.items() if h > a) / n,
        "draw": sum(c for (h, a), c in tally.items() if h == a) / n,
        "away_win": sum(c for (h, a), c in tally.items() if h < a) / n,
        "top_scores": sorted(((h, a, c / n) for (h, a), c in tally.items()),
                             key=lambda x: x[2], reverse=True)[:10],
    }

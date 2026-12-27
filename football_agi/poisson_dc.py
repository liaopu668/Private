"""Independent Poisson score model with the Dixon-Coles low-score adjustment."""
import math


def poisson_pmf(k: int, rate: float) -> float:
    if k < 0 or int(k) != k or rate < 0:
        raise ValueError("k must be a non-negative integer and rate non-negative")
    return math.exp(-rate) * rate ** k / math.factorial(k) if rate else float(k == 0)


def dc_tau(home_goals: int, away_goals: int, home_rate: float,
          away_rate: float, rho: float) -> float:
    x, y = home_goals, away_goals
    if x == 0 and y == 0:
        return 1 - home_rate * away_rate * rho
    if x == 0 and y == 1:
        return 1 + home_rate * rho
    if x == 1 and y == 0:
        return 1 + away_rate * rho
    if x == 1 and y == 1:
        return 1 - rho
    return 1.0


def score_matrix(home_rate: float, away_rate: float, max_goals: int = 8,
                 rho: float = 0.0):
    if home_rate < 0 or away_rate < 0 or max_goals < 1:
        raise ValueError("rates must be non-negative and max_goals >= 1")
    matrix = []
    for h in range(max_goals + 1):
        row = []
        for a in range(max_goals + 1):
            p = poisson_pmf(h, home_rate) * poisson_pmf(a, away_rate)
            row.append(max(0.0, p * dc_tau(h, a, home_rate, away_rate, rho)))
        matrix.append(row)
    total = sum(map(sum, matrix))
    if total <= 0:
        raise ValueError("score matrix has zero mass")
    return [[p / total for p in row] for row in matrix]


def summarize_1x2(matrix):
    home = draw = away = 0.0
    for h, row in enumerate(matrix):
        for a, p in enumerate(row):
            if h > a: home += p
            elif h == a: draw += p
            else: away += p
    total = home + draw + away
    return (home / total, draw / total, away / total)


def top_scores(matrix, n: int = 5):
    if n < 1: raise ValueError("n must be positive")
    scores = [(h, a, p) for h, row in enumerate(matrix) for a, p in enumerate(row)]
    return sorted(scores, key=lambda item: item[2], reverse=True)[:n]

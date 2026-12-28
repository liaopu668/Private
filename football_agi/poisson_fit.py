"""Fit a regularized independent-Poisson team attack/defence model.

This is a first trainable baseline. It deliberately estimates parameters only from
completed matches supplied by the caller; temporal splitting is a separate,
explicit operation in temporal_split.py.
"""
from collections import Counter
from math import exp, lgamma, log
import numpy as np
from scipy.optimize import minimize


def fit_poisson_model(matches, ridge=0.05, maxiter=1000):
    rows = [m for m in matches if m.get("status", "finished") == "finished"]
    if len(rows) < 10:
        raise ValueError("at least 10 completed matches are required")
    teams = sorted({m[k] for m in rows for k in ("home_team", "away_team")})
    if len(teams) < 2:
        raise ValueError("at least two distinct teams are required")
    index = {team: i for i, team in enumerate(teams)}
    h_idx = np.asarray([index[m["home_team"]] for m in rows], dtype=int)
    a_idx = np.asarray([index[m["away_team"]] for m in rows], dtype=int)
    hg = np.asarray([int(m["home_goals"]) for m in rows], dtype=float)
    ag = np.asarray([int(m["away_goals"]) for m in rows], dtype=float)
    if np.any(hg < 0) or np.any(ag < 0):
        raise ValueError("goal counts must be non-negative")
    n = len(teams)
    # [home intercept, away intercept, home advantage, n attack, n defence]
    x0 = np.zeros(3 + 2 * n)
    x0[0] = log(max(0.2, float(hg.mean())))
    x0[1] = log(max(0.2, float(ag.mean())))
    def objective(params):
        home_base, away_base, home_adv = params[:3]
        attack = params[3:3+n]
        defence = params[3+n:]
        # Centering removes the attack/defence location non-identifiability.
        attack = attack - attack.mean()
        defence = defence - defence.mean()
        lh = np.clip(home_base + home_adv + attack[h_idx] - defence[a_idx], -4, 3)
        la = np.clip(away_base + attack[a_idx] - defence[h_idx], -4, 3)
        lam, mu = np.exp(lh), np.exp(la)
        nll = np.sum(lam - hg * lh + np.vectorize(lgamma)(hg + 1))
        nll += np.sum(mu - ag * la + np.vectorize(lgamma)(ag + 1))
        return float(nll + ridge * (np.sum(attack**2) + np.sum(defence**2)))
    bounds = [(-2.5, 1.5), (-2.5, 1.5), (-0.8, 0.8)] + [(-2.0, 2.0)] * (2*n)
    result = minimize(objective, x0, method="L-BFGS-B", bounds=bounds,
                      options={"maxiter": maxiter, "ftol": 1e-10})
    if not result.success and not np.isfinite(result.fun):
        raise RuntimeError(f"Poisson fit failed: {result.message}")
    p = result.x
    attack = p[3:3+n] - np.mean(p[3:3+n])
    defence = p[3+n:] - np.mean(p[3+n:])
    return {
        "model": "independent_poisson_v1",
        "teams": teams,
        "home_log_rate": float(p[0]),
        "away_log_rate": float(p[1]),
        "home_advantage_log": float(p[2]),
        "ratings": {team: {"attack_log": float(attack[i]),
                           "defence_log": float(defence[i])}
                    for i, team in enumerate(teams)},
        "training_matches": len(rows),
        "objective": float(result.fun),
        "optimizer_success": bool(result.success),
        "optimizer_message": str(result.message),
    }


def predict_goal_rates(model, home_team, away_team):
    ratings = model["ratings"]
    h = ratings.get(home_team, {"attack_log": 0.0, "defence_log": 0.0})
    a = ratings.get(away_team, {"attack_log": 0.0, "defence_log": 0.0})
    home = exp(model["home_log_rate"] + model["home_advantage_log"]
               + h["attack_log"] - a["defence_log"])
    away = exp(model["away_log_rate"] + a["attack_log"] - h["defence_log"])
    return max(0.05, home), max(0.05, away)



def _calendar_date(value):
    from datetime import date, datetime
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        raise ValueError("match_date/reference_date must be ISO calendar dates")


def exponential_time_weights(matches, reference_date=None, decay_rate_per_day=0.003,
                             date_key="match_date"):
    """Return normalized exponential recency weights; decay rate is per calendar day."""
    from datetime import date
    if decay_rate_per_day < 0:
        raise ValueError("decay_rate_per_day must be non-negative")
    if not matches:
        raise ValueError("matches cannot be empty")
    dates = [_calendar_date(m.get(date_key)) for m in matches]
    ref = _calendar_date(reference_date) if reference_date is not None else max(dates)
    ages = [(ref - d).days for d in dates]
    if any(age < 0 for age in ages):
        raise ValueError("reference_date cannot precede a training match")
    raw = np.exp(-float(decay_rate_per_day) * np.asarray(ages, dtype=float))
    # Normalize to mean one so ridge strength remains comparable across samples.
    return raw * (len(raw) / float(raw.sum()))


def fit_dixon_coles_model(matches, ridge=0.05, maxiter=1500, maxfun=15000, rho_bound=0.15,
                          decay_rate_per_day=0.003, reference_date=None):
    """Fit a regularized, time-decayed Dixon-Coles model by weighted MLE.

    All rows must belong to one compatible competition. Weights are based only
    on calendar-date age relative to the training cutoff; same-day rows receive
    identical weights. Set decay_rate_per_day=0 for the unweighted estimator.
    """
    rows = [m for m in matches if m.get("status", "finished") == "finished"]
    if len(rows) < 20:
        raise ValueError("at least 20 completed matches are required for DC fitting")
    teams = sorted({m[k] for m in rows for k in ("home_team", "away_team")})
    if len(teams) < 2:
        raise ValueError("at least two distinct teams are required")
    weights = exponential_time_weights(rows, reference_date, decay_rate_per_day)
    index = {team: i for i, team in enumerate(teams)}
    hi = np.asarray([index[m["home_team"]] for m in rows], dtype=int)
    ai = np.asarray([index[m["away_team"]] for m in rows], dtype=int)
    hg = np.asarray([int(m["home_goals"]) for m in rows], dtype=int)
    ag = np.asarray([int(m["away_goals"]) for m in rows], dtype=int)
    if np.any(hg < 0) or np.any(ag < 0):
        raise ValueError("goal counts must be non-negative")
    n = len(teams)
    x0 = np.zeros(4 + 2*n)
    x0[0] = log(max(0.2, float(np.average(hg, weights=weights))))
    x0[1] = log(max(0.2, float(np.average(ag, weights=weights))))

    def objective(p):
        hb, ab, ha, rho = p[:4]
        attack = p[4:4+n] - np.mean(p[4:4+n])
        defence = p[4+n:] - np.mean(p[4+n:])
        lh = np.clip(hb + ha + attack[hi] - defence[ai], -4.0, 2.5)
        la = np.clip(ab + attack[ai] - defence[hi], -4.0, 2.5)
        lam, mu = np.exp(lh), np.exp(la)
        logp = lam + mu - hg*lh - ag*la
        logp += np.asarray([lgamma(int(x)+1) for x in hg])
        logp += np.asarray([lgamma(int(x)+1) for x in ag])
        tau = np.ones(len(rows), dtype=float)
        both0 = (hg == 0) & (ag == 0)
        h01 = (hg == 0) & (ag == 1)
        h10 = (hg == 1) & (ag == 0)
        both1 = (hg == 1) & (ag == 1)
        tau[both0] = 1.0 - lam[both0]*mu[both0]*rho
        tau[h01] = 1.0 + lam[h01]*rho
        tau[h10] = 1.0 + mu[h10]*rho
        tau[both1] = 1.0 - rho
        if np.any(tau <= 1e-8):
            return 1e12 + float(np.sum(np.minimum(tau, 0.0)**2))*1e8
        nll = float(np.sum(weights * (logp - np.log(tau))))
        return nll + ridge*float(np.sum(attack**2) + np.sum(defence**2))

    bounds = [(-2.5, 1.5), (-2.5, 1.5), (-0.8, 0.8),
              (-rho_bound, rho_bound)] + [(-2.0, 2.0)]*(2*n)
    result = minimize(objective, x0, method="L-BFGS-B", bounds=bounds,
                      options={"maxiter": maxiter, "maxfun": maxfun, "ftol": 1e-10})
    if not result.success:
        raise RuntimeError(f"Dixon-Coles fit did not converge: {result.message}")
    p = result.x
    attack = p[4:4+n] - np.mean(p[4:4+n])
    defence = p[4+n:] - np.mean(p[4+n:])
    ref = _calendar_date(reference_date) if reference_date is not None else max(
        _calendar_date(m["match_date"]) for m in rows)
    return {
        "model": "time_decayed_dixon_coles_v1",
        "teams": teams,
        "home_log_rate": float(p[0]),
        "away_log_rate": float(p[1]),
        "home_advantage_log": float(p[2]),
        "rho": float(p[3]),
        "ratings": {team: {"attack_log": float(attack[i]),
                           "defence_log": float(defence[i])}
                    for i, team in enumerate(teams)},
        "training_matches": len(rows),
        "reference_date": ref.isoformat(),
        "decay_rate_per_day": float(decay_rate_per_day),
        "effective_weight_sum": float(weights.sum()),
        "effective_sample_size": float(weights.sum()**2 / np.sum(weights**2)),
        "objective": float(result.fun),
        "optimizer_success": bool(result.success),
        "optimizer_message": str(result.message),
    }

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



def fit_dixon_coles_model(matches, ridge=0.05, maxiter=1500, rho_bound=0.15):
    """Fit team attack/defence, home advantage and Dixon-Coles rho by MLE.

    Matches must be completed results from a single competition/compatible
    scoring environment. Time decay and multi-league hierarchical pooling are
    intentionally not implied by this estimator.
    """
    rows = [m for m in matches if m.get("status", "finished") == "finished"]
    if len(rows) < 20:
        raise ValueError("at least 20 completed matches are required for DC fitting")
    teams = sorted({m[k] for m in rows for k in ("home_team", "away_team")})
    if len(teams) < 2:
        raise ValueError("at least two distinct teams are required")
    index = {team: i for i, team in enumerate(teams)}
    hi = np.asarray([index[m["home_team"]] for m in rows], dtype=int)
    ai = np.asarray([index[m["away_team"]] for m in rows], dtype=int)
    hg = np.asarray([int(m["home_goals"]) for m in rows], dtype=int)
    ag = np.asarray([int(m["away_goals"]) for m in rows], dtype=int)
    if np.any(hg < 0) or np.any(ag < 0):
        raise ValueError("goal counts must be non-negative")
    n = len(teams)
    # intercepts, home advantage, rho, attack[n], defence[n]
    x0 = np.zeros(4 + 2*n)
    x0[0] = log(max(0.2, float(hg.mean())))
    x0[1] = log(max(0.2, float(ag.mean())))
    def objective(p):
        hb, ab, ha, rho = p[:4]
        attack = p[4:4+n] - np.mean(p[4:4+n])
        defence = p[4+n:] - np.mean(p[4+n:])
        lh = np.clip(hb + ha + attack[hi] - defence[ai], -4.0, 2.5)
        la = np.clip(ab + attack[ai] - defence[hi], -4.0, 2.5)
        lam, mu = np.exp(lh), np.exp(la)
        # Poisson log likelihood, with DC tau adjustment only for 0/1 scores.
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
        nll = float(np.sum(logp - np.log(tau)))
        return nll + ridge*float(np.sum(attack**2) + np.sum(defence**2))
    bounds = [(-2.5, 1.5), (-2.5, 1.5), (-0.8, 0.8),
              (-rho_bound, rho_bound)] + [(-2.0, 2.0)]*(2*n)
    result = minimize(objective, x0, method="L-BFGS-B", bounds=bounds,
                      options={"maxiter": maxiter, "ftol": 1e-10})
    if not result.success:
        raise RuntimeError(f"Dixon-Coles fit did not converge: {result.message}")
    p = result.x
    attack = p[4:4+n] - np.mean(p[4:4+n])
    defence = p[4+n:] - np.mean(p[4+n:])
    return {
        "model": "dixon_coles_v1",
        "teams": teams,
        "home_log_rate": float(p[0]),
        "away_log_rate": float(p[1]),
        "home_advantage_log": float(p[2]),
        "rho": float(p[3]),
        "ratings": {team: {"attack_log": float(attack[i]),
                           "defence_log": float(defence[i])}
                    for i, team in enumerate(teams)},
        "training_matches": len(rows),
        "objective": float(result.fun),
        "optimizer_success": bool(result.success),
        "optimizer_message": str(result.message),
    }

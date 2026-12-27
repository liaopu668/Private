"""Simple time-decayed attack/defence ratings; baseline for later fitted models."""
from math import exp


def estimate_team_strength(matches, as_of, half_life_days=180.0, prior_rate=1.25):
    if half_life_days <= 0 or prior_rate <= 0:
        raise ValueError("half_life_days and prior_rate must be positive")
    teams = {}
    for m in matches:
        if m["kickoff_utc"] >= as_of:
            continue
        age_days = (as_of - m["kickoff_utc"]).total_seconds() / 86400.0
        weight = exp(-0.69314718056 * age_days / half_life_days)
        home, away = m["home_team"], m["away_team"]
        for team in (home, away):
            teams.setdefault(team, {"gf": 0.0, "ga": 0.0, "games_w": 0.0})
        teams[home]["gf"] += m["home_goals"] * weight
        teams[home]["ga"] += m["away_goals"] * weight
        teams[home]["games_w"] += weight
        teams[away]["gf"] += m["away_goals"] * weight
        teams[away]["ga"] += m["home_goals"] * weight
        teams[away]["games_w"] += weight
    result = {}
    for team, s in teams.items():
        # Shrink low-sample estimates toward the prior instead of trusting tiny samples.
        denom = s["games_w"] + 4.0
        attack = (s["gf"] + 4.0 * prior_rate) / denom / prior_rate
        defence = (s["ga"] + 4.0 * prior_rate) / denom / prior_rate
        result[team] = {"attack": attack, "defence": defence, "weighted_games": s["games_w"]}
    return result


def expected_goal_rates(home_team, away_team, ratings, league_home_rate=1.45,
                        league_away_rate=1.15, home_advantage=1.0):
    h = ratings.get(home_team, {"attack": 1.0, "defence": 1.0})
    a = ratings.get(away_team, {"attack": 1.0, "defence": 1.0})
    home_rate = league_home_rate * h["attack"] * a["defence"] * home_advantage
    away_rate = league_away_rate * a["attack"] * h["defence"]
    return max(0.05, home_rate), max(0.05, away_rate)

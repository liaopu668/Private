"""Competition-aware, shrinkage-based expected-goals baseline.

This V69 baseline uses regulation-time goals from completed historical matches.
It does not label goals as xG. All observations on/after the cutoff are excluded.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from math import exp


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        raise ValueError("match_date must be an ISO calendar date")


def fit_league_baseline(matches, as_of_date=None, prior_strength=20.0,
                        decay_rate_per_day=0.0):
    """Fit league goal rates and team attack/conceded multipliers.

    prior_strength is the equivalent number of matches used to shrink league
    rates toward the pooled global home/away rates and team rates toward 1.0.
    """
    if prior_strength <= 0 or decay_rate_per_day < 0:
        raise ValueError("prior_strength must be positive and decay non-negative")
    rows = []
    for match in matches:
        if match.get("status", "finished") != "finished":
            continue
        day = _day(match.get("match_date") or match.get("kickoff_utc"))
        if as_of_date is not None and day >= _day(as_of_date):
            continue
        hg, ag = match.get("home_goals"), match.get("away_goals")
        if not isinstance(hg, int) or not isinstance(ag, int) or hg < 0 or ag < 0:
            raise ValueError("finished matches require non-negative integer goals")
        league = str(match.get("league") or "").strip()
        home, away = str(match.get("home_team") or "").strip(), str(match.get("away_team") or "").strip()
        if not league or not home or not away or home == away:
            raise ValueError("league and distinct home/away team names are required")
        rows.append((day, league, home, away, hg, ag))
    if len(rows) < 10:
        raise ValueError("at least 10 eligible completed matches are required")
    cutoff = _day(as_of_date) if as_of_date is not None else max(r[0] for r in rows) + timedelta(days=1)
    weighted = []
    for day, league, home, away, hg, ag in rows:
        age = (cutoff - day).days
        if age < 0:
            continue
        weight = exp(-decay_rate_per_day * age)
        weighted.append((league, home, away, hg, ag, weight))
    if len(weighted) < 10:
        raise ValueError("fewer than 10 eligible matches remain at cutoff")

    global_home = sum(hg*w for _,_,_,hg,_,w in weighted) / sum(w for *_,w in weighted)
    global_away = sum(ag*w for _,_,_,_,ag,w in weighted) / sum(w for *_,w in weighted)
    if global_home <= 0 or global_away <= 0:
        raise ValueError("pooled goal rates must be positive")

    leagues = defaultdict(lambda: {"matches": 0.0, "home": 0.0, "away": 0.0, "teams": defaultdict(lambda: {"played": 0.0, "gf": 0.0, "ga": 0.0})})
    for league, home, away, hg, ag, w in weighted:
        item = leagues[league]
        item["matches"] += w
        item["home"] += hg*w
        item["away"] += ag*w
        item["teams"][home]["played"] += w
        item["teams"][home]["gf"] += hg*w
        item["teams"][home]["ga"] += ag*w
        item["teams"][away]["played"] += w
        item["teams"][away]["gf"] += ag*w
        item["teams"][away]["ga"] += hg*w

    output = {}
    for league, item in leagues.items():
        n = item["matches"]
        home_rate = (item["home"] + prior_strength*global_home) / (n + prior_strength)
        away_rate = (item["away"] + prior_strength*global_away) / (n + prior_strength)
        teams = {}
        for team, stats in item["teams"].items():
            played = stats["played"]
            # Team scoring is normalized to its venue-specific league baseline;
            # conceded multiplier >1 denotes a weaker-than-average defence.
            team_home = (stats["gf"] + prior_strength*home_rate) / (played + prior_strength)
            team_away = (stats["gf"] + prior_strength*away_rate) / (played + prior_strength)
            conceded_home = (stats["ga"] + prior_strength*away_rate) / (played + prior_strength)
            conceded_away = (stats["ga"] + prior_strength*home_rate) / (played + prior_strength)
            teams[team] = {
                "attack": ((team_home/home_rate) + (team_away/away_rate))/2.0,
                "concede": ((conceded_home/away_rate) + (conceded_away/home_rate))/2.0,
                "weighted_matches": played,
            }
        output[league] = {
            "home_goal_rate": home_rate,
            "away_goal_rate": away_rate,
            "weighted_matches": n,
            "teams": teams,
        }
    return {
        "model": "v69_shrunk_league_goal_baseline",
        "target_metric": "regulation_time_goals_not_xg",
        "as_of_date_exclusive": cutoff.isoformat(),
        "training_matches": len(weighted),
        "prior_strength_matches": float(prior_strength),
        "decay_rate_per_day": float(decay_rate_per_day),
        "global_home_goal_rate": global_home,
        "global_away_goal_rate": global_away,
        "leagues": output,
    }


def predict_expected_goals(model, league, home_team, away_team):
    """Return home/away lambda; unseen teams shrink to neutral multipliers."""
    comp = model["leagues"].get(league)
    if comp is None:
        raise KeyError("league is absent from fitted baseline")
    home = comp["teams"].get(home_team, {"attack": 1.0, "concede": 1.0})
    away = comp["teams"].get(away_team, {"attack": 1.0, "concede": 1.0})
    lam_home = comp["home_goal_rate"] * home["attack"] * away["concede"]
    lam_away = comp["away_goal_rate"] * away["attack"] * home["concede"]
    return max(0.05, float(lam_home)), max(0.05, float(lam_away))

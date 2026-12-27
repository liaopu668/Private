"""Build leakage-aware 1X2 training rows from completed historical matches."""
from collections import defaultdict
from datetime import date


def build_1x2_training_rows(matches, min_prior_matches=3):
    ordered = sorted(matches, key=lambda r: r["match_date"])
    team_history = defaultdict(list)
    output = []
    for match in ordered:
        if match.get("status") != "finished":
            continue
        match_day = date.fromisoformat(match["match_date"])
        home, away = match["home_team"], match["away_team"]
        h_hist, a_hist = team_history[home], team_history[away]
        if len(h_hist) >= min_prior_matches and len(a_hist) >= min_prior_matches:
            def averages(history):
                n = len(history)
                return (sum(x[0] for x in history) / n, sum(x[1] for x in history) / n)
            h_gf, h_ga = averages(h_hist)
            a_gf, a_ga = averages(a_hist)
            hg, ag = int(match["home_goals"]), int(match["away_goals"])
            outcome = 0 if hg > ag else 1 if hg == ag else 2
            output.append({
                "match_id": match["match_id"],
                "match_date": match_day.isoformat(),
                "home_team": home,
                "away_team": away,
                "home_prior_games": len(h_hist),
                "away_prior_games": len(a_hist),
                "home_prior_gf_avg": h_gf,
                "home_prior_ga_avg": h_ga,
                "away_prior_gf_avg": a_gf,
                "away_prior_ga_avg": a_ga,
                "target_1x2": outcome
            })
        # Update history only after the target fixture features have been created.
        hg, ag = int(match["home_goals"]), int(match["away_goals"])
        team_history[home].append((hg, ag))
        team_history[away].append((ag, hg))
    return output

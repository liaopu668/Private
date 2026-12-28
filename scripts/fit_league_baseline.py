"""Fit the V69 shrinkage-based league goal baseline."""
import argparse
import json
from pathlib import Path

from football_agi.data_io import load_normalized_matches_csv
from football_agi.league_baseline import fit_league_baseline, predict_expected_goals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matches", required=True, help="normalized match CSV")
    parser.add_argument("--as-of-date", required=True, help="exclusive ISO date cutoff")
    parser.add_argument("--prior-strength", type=float, default=20.0)
    parser.add_argument("--decay-rate-per-day", type=float, default=0.003)
    parser.add_argument("--model-out", default="artifacts/v69_league_baseline.json")
    parser.add_argument("--league", help="optional league code for a single fixture prediction")
    parser.add_argument("--home-team")
    parser.add_argument("--away-team")
    args = parser.parse_args()

    matches = load_normalized_matches_csv(args.matches)
    model = fit_league_baseline(
        matches, as_of_date=args.as_of_date,
        prior_strength=args.prior_strength,
        decay_rate_per_day=args.decay_rate_per_day,
    )
    if bool(args.home_team) != bool(args.away_team):
        parser.error("--home-team and --away-team must be supplied together")
    if args.league and args.home_team and args.away_team:
        home, away = predict_expected_goals(model, args.league, args.home_team, args.away_team)
        model["fixture_prediction"] = {
            "league": args.league, "home_team": args.home_team,
            "away_team": args.away_team, "lambda_home": home, "lambda_away": away,
        }
    Path(args.model_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.model_out).write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(model, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

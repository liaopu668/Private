"""Compare Dixon-Coles, proportional no-vig market and validation-tuned blend out of sample."""
import argparse
import json
from pathlib import Path

from football_agi.calibration import fit_temperature, temperature_scale
from football_agi.data_io import (latest_pre_kickoff_snapshot,
                                  load_normalized_matches_csv, load_odds_csv)
from football_agi.ensemble import blend_probabilities, fit_model_market_weight
from football_agi.metrics import (accuracy, expected_calibration_error, log_loss,
                                  multiclass_brier)
from football_agi.market_consensus import align_pre_kickoff_market_consensus
from football_agi.odds_normalizer import normalize_decimal_odds
from football_agi.poisson_dc import score_matrix, summarize_1x2
from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
from football_agi.temporal_split import chronological_date_split


_SELECTIONS = {
    "H": "H", "HOME": "H", "1": "H",
    "D": "D", "DRAW": "D", "X": "D",
    "A": "A", "AWAY": "A", "2": "A",
}


def market_probabilities(snapshot):
    """Return H/D/A proportional de-vig probabilities; reject ambiguous selections."""
    selected = {}
    for label, odds in zip(snapshot["selections"], snapshot["odds"]):
        key = _SELECTIONS.get(str(label).strip().upper())
        if key is None or key in selected:
            raise ValueError("1X2 snapshot must contain one unambiguous H/D/A selection")
        selected[key] = float(odds)
    if set(selected) != {"H", "D", "A"}:
        raise ValueError("1X2 snapshot must contain exactly H, D and A")
    return normalize_decimal_odds((selected["H"], selected["D"], selected["A"]))["probabilities"]


def align_market_rows(matches, odds_snapshots, bookmaker, phase):
    """Attach the latest matching pre-kickoff 1X2 snapshot to each fixture."""
    by_match = {}
    for match in matches:
        kickoff = match.get("kickoff_utc")
        if kickoff is None:
            continue
        eligible = [s for s in odds_snapshots
                    if s["match_id"] == match["match_id"]
                    and s["bookmaker"] == bookmaker
                    and s["market"].strip().lower() == "1x2"
                    and s["phase"].strip().lower() == phase.lower()]
        snapshot = latest_pre_kickoff_snapshot(eligible, kickoff, market="1x2")
        if snapshot is None:
            continue
        try:
            probs = market_probabilities(snapshot)
        except ValueError:
            continue
        by_match[match["match_id"]] = probs
    return by_match


def _forecast(model, matches):
    forecasts = {}
    for match in matches:
        home_rate, away_rate = predict_goal_rates(
            model, match["home_team"], match["away_team"])
        matrix = score_matrix(home_rate, away_rate, max_goals=10, rho=model["rho"])
        hg, ag = int(match["home_goals"]), int(match["away_goals"])
        forecasts[match["match_id"]] = {
            "probabilities": summarize_1x2(matrix),
            "actual": 0 if hg > ag else 1 if hg == ag else 2,
        }
    return forecasts


def _metrics(probabilities, actual):
    predicted = [max(range(len(row)), key=row.__getitem__) for row in probabilities]
    return {
        "n": len(actual),
        "accuracy_1x2": accuracy(predicted, actual),
        "log_loss_1x2": log_loss(probabilities, actual),
        "brier_1x2": multiclass_brier(probabilities, actual),
        "ece_1x2": expected_calibration_error(probabilities, actual),
    }


def evaluate_comparison(matches_path, odds_path, league, bookmaker, phase,
                        train_fraction=0.70, validation_fraction=0.15,
                        decay_rate_per_day=0.003, min_consensus_bookmakers=2,
                        max_market_age_hours=None):
    all_rows = load_normalized_matches_csv(matches_path)
    rows = [r for r in all_rows if r["league"] == league and r["status"] == "finished"]
    if len(rows) < 80:
        raise ValueError("at least 80 completed league matches are required")
    splits = chronological_date_split(rows, train_fraction, validation_fraction)
    if len(splits["train"]) < 20 or len(splits["validation"]) < 30 or len(splits["test"]) < 1:
        raise ValueError("require train>=20, validation>=30 and test>=1")
    odds = load_odds_csv(odds_path)
    consensus_audit = {"validation": {}, "test": {}}
    if bookmaker.strip().lower() == "consensus":
        val_result = align_pre_kickoff_market_consensus(
            splits["validation"], odds, phase,
            min_bookmakers=min_consensus_bookmakers,
            max_age_hours=max_market_age_hours)
        test_result = align_pre_kickoff_market_consensus(
            splits["test"], odds, phase,
            min_bookmakers=min_consensus_bookmakers,
            max_age_hours=max_market_age_hours)
        val_market, test_market = val_result["probabilities"], test_result["probabilities"]
        consensus_audit = {"validation": val_result["audit"], "test": test_result["audit"]}
    else:
        val_market = align_market_rows(splits["validation"], odds, bookmaker, phase)
        test_market = align_market_rows(splits["test"], odds, bookmaker, phase)
    val_rows = [r for r in splits["validation"] if r["match_id"] in val_market]
    test_rows = [r for r in splits["test"] if r["match_id"] in test_market]
    if len(val_rows) < 30:
        raise ValueError("fewer than 30 validation fixtures have valid pre-kickoff market odds")
    if not test_rows:
        raise ValueError("no test fixtures have valid pre-kickoff market odds")

    model = fit_dixon_coles_model(
        splits["train"], decay_rate_per_day=decay_rate_per_day)
    val_forecasts = _forecast(model, val_rows)
    test_forecasts = _forecast(model, test_rows)
    val_model = [val_forecasts[r["match_id"]]["probabilities"] for r in val_rows]
    val_market_probs = [val_market[r["match_id"]] for r in val_rows]
    val_actual = [val_forecasts[r["match_id"]]["actual"] for r in val_rows]

    temperature = fit_temperature(val_model, val_actual, min_samples=30)
    val_calibrated = [temperature_scale(p, temperature["temperature"]) for p in val_model]
    blend_fit = fit_model_market_weight(
        val_calibrated, val_market_probs, val_actual, min_samples=30)

    test_model_raw = [test_forecasts[r["match_id"]]["probabilities"] for r in test_rows]
    test_model = [temperature_scale(p, temperature["temperature"]) for p in test_model_raw]
    test_market_probs = [test_market[r["match_id"]] for r in test_rows]
    test_actual = [test_forecasts[r["match_id"]]["actual"] for r in test_rows]
    weight = blend_fit["model_weight"]
    test_blend = [blend_probabilities(m, market, weight)
                  for m, market in zip(test_model, test_market_probs)]

    return {
        "league": league,
        "bookmaker": bookmaker,
        "odds_phase": phase,
        "market_source_audit": consensus_audit,
        "market_consensus_settings": ({"minimum_bookmakers": min_consensus_bookmakers,
                                       "maximum_quote_age_hours": max_market_age_hours,
                                       "aggregation": "componentwise_median_then_renormalize"}
                                      if bookmaker.strip().lower() == "consensus" else None),
        "split_boundaries": splits["date_boundaries"],
        "training_matches": len(splits["train"]),
        "validation_matches_total": len(splits["validation"]),
        "validation_common_market_matches": len(val_rows),
        "test_matches_total": len(splits["test"]),
        "test_common_market_matches": len(test_rows),
        "market_coverage": {
            "validation": len(val_rows) / len(splits["validation"]),
            "test": len(test_rows) / len(splits["test"]),
        },
        "validation_only_tuning": {
            "model_temperature": temperature,
            "blend_fit": blend_fit,
        },
        "untouched_test_common_cohort": {
            "dixon_coles_calibrated": _metrics(test_model, test_actual),
            "market_proportional_de_vig": _metrics(test_market_probs, test_actual),
            "dc_market_blend": _metrics(test_blend, test_actual),
        },
        "methodology": {
            "market_de_vig": "proportional normalization of reciprocal decimal odds; not Shin",
            "snapshot_rule": ("for consensus, latest valid quote per bookmaker strictly before known kickoff; otherwise exact bookmaker and phase with latest pre-kickoff capture"),
            "consensus_rule": "componentwise median of bookmaker proportional no-vig H/D/A probabilities, then renormalized; minimum bookmaker count enforced",
            "cohort_rule": "all three forecasts evaluated on identical fixtures with valid pre-kickoff odds",
            "calibration_rule": "temperature and blend weight fitted only on validation cohort",
            "split_rule": "calendar-date chronological split; same-date matches stay together",
        },
        "limitations": [
            "date-only fixtures without verified kickoff timestamps are excluded from market comparison",
            "a single bookmaker and odds phase are evaluated; results do not establish betting profitability",
            "the final test period must not be used to tune model settings",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matches", required=True)
    parser.add_argument("--odds", required=True)
    parser.add_argument("--league", required=True)
    parser.add_argument("--bookmaker", required=True, help="exact bookmaker ID, or consensus for multi-book median")
    parser.add_argument("--min-consensus-bookmakers", type=int, default=2)
    parser.add_argument("--max-market-age-hours", type=float, default=None, help="optional quote freshness limit for consensus mode")
    parser.add_argument("--phase", choices=("observed", "opening", "live", "closing"), default="closing")
    parser.add_argument("--decay-rate-per-day", type=float, default=0.003)
    parser.add_argument("--out", default="artifacts/model_market_comparison.json")
    args = parser.parse_args()
    report = evaluate_comparison(
        args.matches, args.odds, args.league, args.bookmaker, args.phase,
        decay_rate_per_day=args.decay_rate_per_day,
        min_consensus_bookmakers=args.min_consensus_bookmakers,
        max_market_age_hours=args.max_market_age_hours)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

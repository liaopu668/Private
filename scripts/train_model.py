"""Train Dixon-Coles on the chronological train split and evaluate untouched test data."""
import argparse
import json
from pathlib import Path

from football_agi.calibration import fit_temperature, temperature_scale
from football_agi.data_io import load_normalized_matches_csv
from football_agi.metrics import (accuracy, expected_calibration_error, log_loss,
                                  multiclass_brier, scoreline_topk_accuracy)
from football_agi.poisson_dc import score_matrix, summarize_1x2
from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
from football_agi.temporal_split import chronological_date_split


def _forecast(model, matches):
    probabilities, scores, actual, actual_scores = [], [], [], []
    for match in matches:
        if match.get("status") != "finished":
            continue
        home_rate, away_rate = predict_goal_rates(
            model, match["home_team"], match["away_team"])
        matrix = score_matrix(home_rate, away_rate, max_goals=10,
                              rho=model["rho"])
        probabilities.append(summarize_1x2(matrix))
        scores.append(matrix)
        hg, ag = int(match["home_goals"]), int(match["away_goals"])
        actual.append(0 if hg > ag else 1 if hg == ag else 2)
        actual_scores.append((hg, ag))
    return probabilities, scores, actual, actual_scores


def _report(probabilities, scores, actual, actual_scores, temperature):
    calibrated = [temperature_scale(row, temperature) for row in probabilities]
    predicted = [max(range(len(row)), key=row.__getitem__) for row in calibrated]
    return {
        "n": len(actual),
        "temperature": temperature,
        "accuracy_1x2": accuracy(predicted, actual),
        "log_loss_1x2": log_loss(calibrated, actual),
        "brier_1x2": multiclass_brier(calibrated, actual),
        "ece_1x2": expected_calibration_error(calibrated, actual),
        "scoreline_top1": scoreline_topk_accuracy(scores, actual_scores, 1),
        "scoreline_top3": scoreline_topk_accuracy(scores, actual_scores, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matches", required=True)
    parser.add_argument("--league", required=True,
                        help="single competition code; do not pool unlike leagues blindly")
    parser.add_argument("--model-out", default="artifacts/dixon_coles_model.json")
    parser.add_argument("--report-out", default="artifacts/backtest_report.json")
    parser.add_argument("--train-fraction", type=float, default=0.70)
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument("--decay-rate-per-day", type=float, default=0.003)
    args = parser.parse_args()

    all_matches = load_normalized_matches_csv(args.matches)
    matches = [m for m in all_matches
               if m["league"] == args.league and m["status"] == "finished"]
    if len(matches) < 60:
        raise SystemExit("need at least 60 completed matches in the selected league")
    splits = chronological_date_split(
        matches, args.train_fraction, args.validation_fraction)
    if len(splits["train"]) < 20 or len(splits["validation"]) < 20 or len(splits["test"]) < 1:
        raise SystemExit("split too small: require train>=20, validation>=20 and test>=1")
    model = fit_dixon_coles_model(splits["train"],
                                  decay_rate_per_day=args.decay_rate_per_day)
    val_p, _, val_y, _ = _forecast(model, splits["validation"])
    calibration = fit_temperature(val_p, val_y, min_samples=20)
    test_p, test_scores, test_y, test_actual_scores = _forecast(model, splits["test"])
    test_report = _report(test_p, test_scores, test_y, test_actual_scores,
                          calibration["temperature"])
    model_artifact = {
        "model": model,
        "calibration": calibration,
        "league": args.league,
        "split_boundaries": splits["date_boundaries"],
        "train_matches": len(splits["train"]),
        "validation_matches": len(splits["validation"]),
        "test_matches": len(splits["test"]),
    }
    report = {
        "league": args.league,
        "split_boundaries": splits["date_boundaries"],
        "training_matches": len(splits["train"]),
        "validation_temperature_fit": calibration,
        "untouched_test": test_report,
        "warning": "Metrics are only meaningful if source coverage, team identities and timestamps are audited. Test period must remain untouched during model selection.",
    }
    for output in (args.model_out, args.report_out):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.model_out).write_text(json.dumps(model_artifact, ensure_ascii=False,
                                               indent=2), encoding="utf-8")
    Path(args.report_out).write_text(json.dumps(report, ensure_ascii=False,
                                                indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

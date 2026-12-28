"""Evaluate expanding-window Dixon-Coles forecasts on explicit forward windows."""
import argparse
import json
from pathlib import Path

from football_agi.data_io import load_normalized_matches_csv
from football_agi.metrics import (accuracy, expected_calibration_error, log_loss,
                                  multiclass_brier, scoreline_topk_accuracy)
from football_agi.poisson_dc import score_matrix, summarize_1x2
from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
from football_agi.temporal_split import rolling_origin_splits


def evaluate(model, matches):
    probs, matrices, actual, scores = [], [], [], []
    for row in matches:
        if row.get("status") != "finished":
            continue
        home, away = predict_goal_rates(model, row["home_team"], row["away_team"])
        matrix = score_matrix(home, away, max_goals=10, rho=model["rho"])
        probs.append(summarize_1x2(matrix))
        matrices.append(matrix)
        hg, ag = int(row["home_goals"]), int(row["away_goals"])
        actual.append(0 if hg > ag else 1 if hg == ag else 2)
        scores.append((hg, ag))
    if not actual:
        raise ValueError("test fold has no completed matches")
    predicted = [max(range(3), key=p.__getitem__) for p in probs]
    return {
        "n": len(actual),
        "accuracy_1x2": accuracy(predicted, actual),
        "log_loss_1x2": log_loss(probs, actual),
        "brier_1x2": multiclass_brier(probs, actual),
        "ece_1x2": expected_calibration_error(probs, actual),
        "scoreline_top1": scoreline_topk_accuracy(matrices, scores, 1),
        "scoreline_top3": scoreline_topk_accuracy(matrices, scores, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matches", required=True)
    parser.add_argument("--league", required=True)
    parser.add_argument("--test-starts", nargs="+", required=True,
                        help="ISO dates marking forward test-window starts")
    parser.add_argument("--window-days", type=int, default=28)
    parser.add_argument("--decay-rate-per-day", type=float, default=0.003)
    parser.add_argument("--min-train", type=int, default=60)
    parser.add_argument("--out", default="artifacts/rolling_backtest.json")
    args = parser.parse_args()

    all_rows = load_normalized_matches_csv(args.matches)
    rows = [r for r in all_rows
            if r["league"] == args.league and r["status"] == "finished"]
    folds = rolling_origin_splits(
        rows, args.test_starts, test_window_days=args.window_days,
        min_train_matches=args.min_train)
    if not folds:
        raise SystemExit("no valid folds: check dates and min-train threshold")

    reports = []
    for number, fold in enumerate(folds, start=1):
        model = fit_dixon_coles_model(
            fold["train"], decay_rate_per_day=args.decay_rate_per_day)
        report = evaluate(model, fold["test"])
        reports.append({
            "fold": number,
            "boundaries": fold["boundaries"],
            "training_matches": len(fold["train"]),
            "test": report,
            "model_reference_date": model["reference_date"],
            "effective_sample_size": model["effective_sample_size"],
            "decay_rate_per_day": model["decay_rate_per_day"],
        })
    total = sum(r["test"]["n"] for r in reports)
    aggregate = {
        "league": args.league,
        "fold_count": len(reports),
        "out_of_fold_matches": total,
        "weighted_accuracy_1x2": sum(r["test"]["accuracy_1x2"] * r["test"]["n"] for r in reports) / total,
        "weighted_log_loss_1x2": sum(r["test"]["log_loss_1x2"] * r["test"]["n"] for r in reports) / total,
        "weighted_brier_1x2": sum(r["test"]["brier_1x2"] * r["test"]["n"] for r in reports) / total,
        "folds": reports,
        "warning": "Overlapping test windows can count a match more than once. Choose non-overlapping starts for unique out-of-fold totals. No market odds or profitability are evaluated.",
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(aggregate, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

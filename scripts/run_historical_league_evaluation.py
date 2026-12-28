"""Run leakage-safe Dixon-Coles evaluation for registry-cleared competitions.

This evaluates match-result forecasting only. It does not evaluate odds,
betting returns, or commercial profitability.
"""
import argparse
import csv
import json
from pathlib import Path

from football_agi.calibration import fit_temperature, temperature_scale
from football_agi.data_quality import audit_match_rows
from football_agi.match_identity import audit_match_identities
from football_agi.metrics import (
    accuracy, expected_calibration_error, log_loss, multiclass_brier,
    scoreline_topk_accuracy,
)
from football_agi.poisson_dc import score_matrix, summarize_1x2
from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
from football_agi.team_names import TeamNameResolver
from football_agi.temporal_split import chronological_date_split


ALLOWED_STATUSES = {"finished", "finished_extra_time", "finished_penalties", "scheduled"}


def _eligible_entries(registry):
    entries = []
    for source in registry.get("sources", []):
        if source.get("allowed_for_model_training") is not True:
            continue
        for item in source.get("staged_files", []):
            if item.get("training_eligible") is True:
                entries.append((source["id"], item))
    return entries


def collect_competition_rows(root, registry, competition_id, resolver):
    root = Path(root).resolve()
    rows, files = [], []
    seen_paths = set()
    for source_id, item in _eligible_entries(registry):
        path_text = str(item.get("path", ""))
        path = (root / path_text).resolve()
        if path_text in seen_paths:
            raise ValueError(f"duplicate registry path: {path_text}")
        seen_paths.add(path_text)
        if root not in path.parents:
            raise ValueError(f"staged path escapes root: {path_text}")
        if not path.is_file():
            raise FileNotFoundError(path_text)
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            batch = list(reader)
        selected = [r for r in batch
                    if (r.get("competition_id") or r.get("league_code")) == competition_id]
        if not selected:
            continue
        files.append({"path": path_text, "rows": len(selected), "source_id": source_id})
        for raw in selected:
            row_source = str(raw.get("source_id", "")).strip()
            if row_source and row_source != source_id:
                raise ValueError(
                    f"source_id mismatch in {path_text}: {row_source!r} != {source_id!r}"
                )
            status = str(raw.get("status", "")).strip().lower()
            if status not in ALLOWED_STATUSES:
                raise ValueError(f"unknown status {status!r} in {path_text}")
            item_row = dict(raw)
            item_row["match_id"] = str(raw["match_id"]).strip()
            item_row["league_code"] = competition_id
            item_row["match_date"] = str(raw["match_date"]).strip()[:10]
            item_row["home_team"] = resolver.resolve(raw["home_team"])
            item_row["away_team"] = resolver.resolve(raw["away_team"])
            item_row["status"] = status
            item_row["kickoff_utc"] = str(raw.get("kickoff_utc") or "").strip()
            item_row["kickoff_time_known"] = str(raw.get("kickoff_time_known", "")).lower()
            rows.append(item_row)
    if not rows:
        raise ValueError(f"no registry-cleared data found for {competition_id}")
    identity = audit_match_identities(rows)
    if identity["invalid_rows"] or identity["duplicate_fixture_count"]:
        raise ValueError(f"fixture identity audit failed for {competition_id}: {identity}")
    return rows, files, identity


def _forecast(model, matches):
    probabilities, score_matrices, actual, actual_scores = [], [], [], []
    for match in matches:
        if match.get("status") != "finished":
            continue
        home_rate, away_rate = predict_goal_rates(
            model, match["home_team"], match["away_team"]
        )
        matrix = score_matrix(home_rate, away_rate, max_goals=10, rho=model["rho"])
        probabilities.append(summarize_1x2(matrix))
        score_matrices.append(matrix)
        home_goals, away_goals = int(match["home_goals"]), int(match["away_goals"])
        actual.append(0 if home_goals > away_goals else 1 if home_goals == away_goals else 2)
        actual_scores.append((home_goals, away_goals))
    return probabilities, score_matrices, actual, actual_scores


def _probability_metrics(probabilities, actual):
    predicted = [max(range(3), key=row.__getitem__) for row in probabilities]
    return {
        "n": len(actual),
        "accuracy_1x2": accuracy(predicted, actual),
        "log_loss_1x2": log_loss(probabilities, actual),
        "brier_1x2": multiclass_brier(probabilities, actual),
        "ece_1x2": expected_calibration_error(probabilities, actual),
    }


def _metrics(probabilities, score_matrices, actual, actual_scores, temperature):
    calibrated = [temperature_scale(row, temperature) for row in probabilities]
    report = _probability_metrics(calibrated, actual)
    report["temperature"] = temperature
    report["scoreline_top1"] = scoreline_topk_accuracy(score_matrices, actual_scores, 1)
    report["scoreline_top3"] = scoreline_topk_accuracy(score_matrices, actual_scores, 3)
    return report


def evaluate_competition(root, registry, aliases_path, competition_id,
                         train_fraction=0.70, validation_fraction=0.15,
                         decay_rate_per_day=0.003):
    resolver = TeamNameResolver.from_json(aliases_path)
    rows, files, identity = collect_competition_rows(
        root, registry, competition_id, resolver
    )
    completed = [row for row in rows if row["status"] == "finished"]
    if len(completed) < 60:
        raise ValueError(f"{competition_id}: fewer than 60 regulation-time completed matches")
    splits = chronological_date_split(
        completed, train_fraction, validation_fraction
    )
    if (len(splits["train"]) < 40 or len(splits["validation"]) < 20
            or len(splits["test"]) < 20):
        raise ValueError(
            f"{competition_id}: insufficient chronological split sizes "
            f"(train={len(splits['train'])}, validation={len(splits['validation'])}, "
            f"test={len(splits['test'])})"
        )
    fit_settings = ({"ridge": 0.5, "maxiter": 3000, "maxfun": 60000}
                    if competition_id == "UEFA_CL" else
                    {"ridge": 0.05, "maxiter": 1500, "maxfun": 15000})
    model = fit_dixon_coles_model(
        splits["train"], decay_rate_per_day=decay_rate_per_day, **fit_settings
    )
    val_p, _, val_y, _ = _forecast(model, splits["validation"])
    calibration = fit_temperature(val_p, val_y, min_samples=20)
    test_p, test_scores, test_y, test_actual_scores = _forecast(
        model, splits["test"]
    )
    test_metrics = _metrics(
        test_p, test_scores, test_y, test_actual_scores,
        calibration["temperature"]
    )
    train_labels = [
        0 if int(row["home_goals"]) > int(row["away_goals"]) else
        1 if int(row["home_goals"]) == int(row["away_goals"]) else 2
        for row in splits["train"]
    ]
    class_counts = [train_labels.count(i) for i in range(3)]
    baseline_prob = tuple((count + 1) / (len(train_labels) + 3) for count in class_counts)
    baseline_metrics = _probability_metrics([baseline_prob] * len(test_y), test_y)
    model_vs_baseline = {
        "accuracy_delta_model_minus_baseline":
            test_metrics["accuracy_1x2"] - baseline_metrics["accuracy_1x2"],
        "log_loss_improvement_baseline_minus_model":
            baseline_metrics["log_loss_1x2"] - test_metrics["log_loss_1x2"],
        "brier_improvement_baseline_minus_model":
            baseline_metrics["brier_1x2"] - test_metrics["brier_1x2"],
    }
    return {
        "competition_id": competition_id,
        "status": "success",
        "source_files": files,
        "source_file_count": len(files),
        "raw_fixture_rows": len(rows),
        "completed_regulation_matches": len(completed),
        "identity_audit": identity,
        "split_boundaries": splits["date_boundaries"],
        "train_matches": len(splits["train"]),
        "validation_matches": len(splits["validation"]),
        "test_matches": len(splits["test"]),
        "validation_temperature_fit": calibration,
        "untouched_test": {
            "dixon_coles": test_metrics,
            "train_frequency_baseline": baseline_metrics,
            "baseline_class_probabilities": list(baseline_prob),
            "model_vs_baseline": model_vs_baseline,
        },
        "market_comparison": "not_available_no_historical_odds",
        "model": {
            "name": model["model"],
            "rho": model["rho"],
            "reference_date": model["reference_date"],
            "decay_rate_per_day": model["decay_rate_per_day"],
            "effective_sample_size": model["effective_sample_size"],
            "optimizer_success": model["optimizer_success"],
            "optimizer_message": model["optimizer_message"],
            "fit_settings": fit_settings,
        },
        "limitations": [
            "results-only forecast evaluation; no historical bookmaker odds were supplied",
            "no ROI, edge, or profitability inference",
            "test period is untouched and must not be used for model tuning",
            "team-name aliases are explicit only; unknown names are preserved unchanged",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default="data/source_registry.json")
    parser.add_argument("--aliases", default="data/team_aliases.json")
    parser.add_argument("--root", default=".")
    parser.add_argument("--competitions", nargs="+",
                        default=["ENG1", "GER1", "ESP1", "ITA1", "FRA1", "UEFA_CL"])
    parser.add_argument("--decay-rate-per-day", type=float, default=0.003)
    parser.add_argument("--out", default="/tmp/football_historical_evaluation.json")
    parser.add_argument("--minimum-successes", type=int, default=1,
                        help="minimum number of competitions that must complete successfully")
    parser.add_argument("--allow-partial", action="store_true",
                        help="record per-competition failures without failing the process")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    registry_path = Path(args.registry)
    if not registry_path.is_absolute():
        registry_path = root / registry_path
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    reports = []
    for competition in args.competitions:
        try:
            reports.append(evaluate_competition(
                root, registry, root / args.aliases,
                competition, decay_rate_per_day=args.decay_rate_per_day
            ))
        except Exception as exc:
            reports.append({
                "competition_id": competition,
                "status": "failed",
                "error": f"{type(exc).__name__}: {exc}",
            })
    successful = sum(item["status"] == "success" for item in reports)
    report = {
        "evaluation_type": "chronological_train_validation_untouched_test",
        "competition_count": len(reports),
        "successful_competitions": successful,
        "failed_competitions": len(reports) - successful,
        "competitions": reports,
        "global_warning": (
            "Metrics are historical result-only model diagnostics, not proof of "
            "future performance or betting profitability. Do not select settings "
            "based on the untouched test results."
        ),
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if successful < args.minimum_successes:
        raise SystemExit(f"only {successful} competitions succeeded; require {args.minimum_successes}")
    if not args.allow_partial and successful != len(reports):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

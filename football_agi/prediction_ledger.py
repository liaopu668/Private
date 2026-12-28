"""Append-only pre-match prediction ledger and regulation-time evaluation.

The ledger stores immutable prediction snapshots separately from result records.
It validates the information cutoff before accepting a forecast and excludes
extra-time/penalty outcomes from 1X2 regulation-time scoring.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from .metrics import accuracy, log_loss, multiclass_brier, scoreline_topk_accuracy


_SCHEMA_VERSION = 1
_OUTCOME_INDEX = {"H": 0, "D": 1, "A": 2}
_REGULATION_STATUS = "regulation_time"
_NON_REGULATION = {"after_extra_time", "penalties", "abandoned", "postponed", "unknown"}


def _timestamp(value, field):
    if not value:
        raise ValueError(f"missing {field}")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include timezone")
    return parsed.astimezone(timezone.utc)


def _probabilities(values):
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("probabilities_1x2 must contain H, D and A")
    probs = [float(x) for x in values]
    if any(not math.isfinite(x) or x < 0 or x > 1 for x in probs):
        raise ValueError("probabilities must be finite and in [0, 1]")
    if abs(sum(probs) - 1.0) > 1e-8:
        raise ValueError("probabilities_1x2 must sum to 1")
    return probs


def _validate_score_matrix(matrix):
    if matrix is None:
        return None
    if not isinstance(matrix, (list, tuple)) or not matrix:
        raise ValueError("score_matrix must be a non-empty 2D array")
    rows = []
    for row in matrix:
        if not isinstance(row, (list, tuple)) or not row:
            raise ValueError("score_matrix rows must be non-empty")
        values = [float(x) for x in row]
        if any(not math.isfinite(x) or x < 0 for x in values):
            raise ValueError("score_matrix values must be finite and non-negative")
        rows.append(values)
    total = sum(sum(row) for row in rows)
    if abs(total - 1.0) > 1e-6:
        raise ValueError("score_matrix probability mass must sum to 1")
    return rows


def validate_prediction(payload):
    """Validate and normalize a pre-match prediction record."""
    record = dict(payload)
    required = ("prediction_id", "match_id", "kickoff_utc", "generated_at_utc",
                "data_cutoff_utc", "model_version")
    for field in required:
        if not record.get(field):
            raise ValueError(f"missing {field}")
    kickoff = _timestamp(record["kickoff_utc"], "kickoff_utc")
    generated = _timestamp(record["generated_at_utc"], "generated_at_utc")
    cutoff = _timestamp(record["data_cutoff_utc"], "data_cutoff_utc")
    if generated >= kickoff:
        raise ValueError("prediction must be generated strictly before kickoff")
    if cutoff > generated:
        raise ValueError("data_cutoff_utc cannot be later than generated_at_utc")
    record["probabilities_1x2"] = _probabilities(record.get("probabilities_1x2"))
    record["score_matrix"] = _validate_score_matrix(record.get("score_matrix"))
    provenance = record.get("source_provenance", [])
    if not isinstance(provenance, list):
        raise ValueError("source_provenance must be a list")
    for item in provenance:
        if not isinstance(item, dict) or not item.get("timestamp_utc"):
            raise ValueError("each provenance item requires timestamp_utc")
        if _timestamp(item["timestamp_utc"], "source timestamp") > cutoff:
            raise ValueError("source observation is later than data_cutoff_utc")
    record.setdefault("risk_flags", [])
    record.setdefault("market_inputs", {})
    record["record_type"] = "prediction"
    record["schema_version"] = _SCHEMA_VERSION
    return record


def validate_result(payload):
    """Validate a separately appended result; regulation time is explicit."""
    record = dict(payload)
    for field in ("prediction_id", "evaluated_at_utc", "status"):
        if not record.get(field):
            raise ValueError(f"missing {field}")
    _timestamp(record["evaluated_at_utc"], "evaluated_at_utc")
    status = str(record["status"]).strip().lower()
    if status not in {_REGULATION_STATUS, *_NON_REGULATION}:
        raise ValueError("unsupported result status")
    record["status"] = status
    if status == _REGULATION_STATUS:
        for field in ("home_goals", "away_goals"):
            value = record.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field} must be a non-negative integer")
    record["record_type"] = "result"
    record["schema_version"] = _SCHEMA_VERSION
    return record


def _read_ledger(path):
    path = Path(path)
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid ledger JSON at line {line_number}") from exc
    return records


def _append_unique(path, record, unique_key):
    path = Path(path)
    records = _read_ledger(path)
    if any(item.get("record_type") == record["record_type"]
           and item.get(unique_key) == record.get(unique_key) for item in records):
        raise ValueError(f"duplicate {record['record_type']} {unique_key}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\\n")
    return record


def append_prediction(path, payload):
    """Append a validated forecast; existing records are never rewritten."""
    record = validate_prediction(payload)
    return _append_unique(path, record, "prediction_id")


def append_result(path, payload):
    """Append a result record, one result per prediction ID."""
    record = validate_result(payload)
    return _append_unique(path, record, "prediction_id")


def evaluate_ledger(path):
    """Evaluate linked regulation-time results; non-regulation results are excluded."""
    records = _read_ledger(path)
    predictions = {r["prediction_id"]: r for r in records
                   if r.get("record_type") == "prediction"}
    results = [r for r in records if r.get("record_type") == "result"]
    scored_probs, actuals, predicted, score_matrices, actual_scores = [], [], [], [], []
    excluded = []
    unlinked = []
    for result in results:
        prediction = predictions.get(result["prediction_id"])
        if prediction is None:
            unlinked.append(result["prediction_id"])
            continue
        if result["status"] != _REGULATION_STATUS:
            excluded.append({"prediction_id": result["prediction_id"],
                             "status": result["status"]})
            continue
        actual = (0 if result["home_goals"] > result["away_goals"] else
                  1 if result["home_goals"] == result["away_goals"] else 2)
        probs = prediction["probabilities_1x2"]
        scored_probs.append(probs)
        actuals.append(actual)
        predicted.append(max(range(3), key=probs.__getitem__))
        if prediction.get("score_matrix") is not None:
            score_matrices.append(prediction["score_matrix"])
            actual_scores.append((result["home_goals"], result["away_goals"]))
    report = {
        "n_regulation_time": len(actuals),
        "n_excluded_non_regulation": len(excluded),
        "unlinked_results": unlinked,
        "excluded_results": excluded,
        "metrics_1x2": None,
        "scoreline_top3_accuracy": None,
        "scope": "regulation time only; extra time and penalties are not 1X2 targets",
    }
    if actuals:
        report["metrics_1x2"] = {
            "accuracy": accuracy(predicted, actuals),
            "log_loss": log_loss(scored_probs, actuals),
            "brier": multiclass_brier(scored_probs, actuals),
        }
    if score_matrices:
        report["scoreline_top3_accuracy"] = scoreline_topk_accuracy(
            score_matrices, actual_scores, k=3)
    return report

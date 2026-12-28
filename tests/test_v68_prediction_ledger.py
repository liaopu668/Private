import json

import pytest

from football_agi.prediction_ledger import (
    append_prediction, append_result, evaluate_ledger, validate_prediction,
)


def _prediction(prediction_id="p1"):
    return {
        "prediction_id": prediction_id,
        "match_id": "match-1",
        "league": "ENG1",
        "kickoff_utc": "2026-12-29T20:00:00Z",
        "generated_at_utc": "2026-12-29T18:00:00Z",
        "data_cutoff_utc": "2026-12-29T17:59:00Z",
        "model_version": "68.0.0",
        "probabilities_1x2": [0.55, 0.25, 0.20],
        "score_matrix": [[0.4, 0.3], [0.2, 0.1]],
        "source_provenance": [{"source": "test-feed",
                               "timestamp_utc": "2026-12-29T17:30:00Z"}],
        "risk_flags": ["lineup_unconfirmed"],
        "market_inputs": {"phase": "observed"},
    }


def _result(prediction_id="p1", status="regulation_time", home=1, away=0):
    return {
        "prediction_id": prediction_id,
        "evaluated_at_utc": "2026-12-30T00:00:00Z",
        "status": status,
        "home_goals": home,
        "away_goals": away,
    }


def test_prediction_rejects_generated_at_or_after_kickoff():
    record = _prediction()
    record["generated_at_utc"] = record["kickoff_utc"]
    with pytest.raises(ValueError, match="strictly before kickoff"):
        validate_prediction(record)


def test_prediction_rejects_data_cutoff_after_generation():
    record = _prediction()
    record["data_cutoff_utc"] = "2026-12-29T18:01:00Z"
    with pytest.raises(ValueError, match="data_cutoff"):
        validate_prediction(record)


def test_prediction_rejects_source_observation_after_cutoff():
    record = _prediction()
    record["source_provenance"][0]["timestamp_utc"] = "2026-12-29T18:00:00Z"
    with pytest.raises(ValueError, match="later than data_cutoff"):
        validate_prediction(record)


def test_prediction_requires_normalized_probability_vector():
    record = _prediction()
    record["probabilities_1x2"] = [0.6, 0.3, 0.2]
    with pytest.raises(ValueError, match="sum to 1"):
        validate_prediction(record)


def test_append_is_immutable_and_rejects_duplicate_prediction_id(tmp_path):
    ledger = tmp_path / "nested" / "ledger.jsonl"
    append_prediction(ledger, _prediction())
    before = ledger.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate prediction"):
        append_prediction(ledger, _prediction())
    assert ledger.read_text(encoding="utf-8") == before
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 1


def test_regulation_result_is_scored_and_scoreline_top3_is_reported(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    append_prediction(ledger, _prediction())
    append_result(ledger, _result(home=1, away=0))
    report = evaluate_ledger(ledger)
    assert report["n_regulation_time"] == 1
    assert report["n_excluded_non_regulation"] == 0
    assert report["metrics_1x2"]["accuracy"] == 1.0
    assert report["scoreline_top3_accuracy"] == 1.0


@pytest.mark.parametrize("status", ["after_extra_time", "penalties", "abandoned", "postponed"])
def test_non_regulation_results_are_excluded(status, tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    append_prediction(ledger, _prediction())
    append_result(ledger, _result(status=status, home=2, away=1))
    report = evaluate_ledger(ledger)
    assert report["n_regulation_time"] == 0
    assert report["metrics_1x2"] is None
    assert report["n_excluded_non_regulation"] == 1


def test_duplicate_result_is_rejected(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    append_prediction(ledger, _prediction())
    append_result(ledger, _result())
    with pytest.raises(ValueError, match="duplicate result"):
        append_result(ledger, _result())


def test_malformed_ledger_line_fails_closed(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("{not-json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid ledger JSON"):
        evaluate_ledger(ledger)


def test_result_requires_non_negative_integer_regulation_score():
    record = _result(home=-1)
    with pytest.raises(ValueError, match="non-negative integer"):
        append_result("/tmp/not-used-ledger.jsonl", record)

import pytest

from scripts.compare_model_market import align_market_rows, market_probabilities


def test_market_probabilities_align_selection_order():
    snapshot = {"selections": ["2", "X", "1"], "odds": [4.0, 3.2, 2.0]}
    result = market_probabilities(snapshot)
    assert sum(result) == pytest.approx(1.0)
    assert result[0] > result[1] > result[2]


def test_market_probabilities_reject_duplicate_or_missing_selection():
    with pytest.raises(ValueError):
        market_probabilities({"selections": ["H", "D", "H"], "odds": [2.0, 3.0, 4.0]})
    with pytest.raises(ValueError):
        market_probabilities({"selections": ["H", "D"], "odds": [2.0, 3.0]})


def test_market_alignment_uses_only_pre_kickoff_matching_bookmaker_phase():
    from datetime import datetime, timezone, timedelta
    kickoff = datetime(2026, 1, 10, 15, tzinfo=timezone.utc)
    match = {"match_id": "m1", "kickoff_utc": kickoff}
    snapshots = [
        {"match_id": "m1", "bookmaker": "BookA", "market": "1x2", "phase": "closing",
         "captured_at_utc": kickoff - timedelta(hours=2),
         "selections": ["H", "D", "A"], "odds": [2.0, 3.0, 4.0]},
        {"match_id": "m1", "bookmaker": "BookA", "market": "1x2", "phase": "closing",
         "captured_at_utc": kickoff + timedelta(minutes=1),
         "selections": ["H", "D", "A"], "odds": [1.8, 3.2, 4.5]},
        {"match_id": "m1", "bookmaker": "BookB", "market": "1x2", "phase": "closing",
         "captured_at_utc": kickoff - timedelta(minutes=5),
         "selections": ["H", "D", "A"], "odds": [1.7, 3.4, 5.0]},
    ]
    aligned = align_market_rows([match], snapshots, "BookA", "closing")
    assert "m1" in aligned
    assert aligned["m1"][0] == pytest.approx((1/2.0) / (1/2.0 + 1/3.0 + 1/4.0))


def test_market_alignment_excludes_date_only_kickoff():
    match = {"match_id": "m2", "kickoff_utc": None}
    assert align_market_rows([match], [], "BookA", "closing") == {}

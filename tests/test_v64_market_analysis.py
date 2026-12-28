import pytest

from football_agi.market_analysis import (
    compare_market_snapshots, cross_bookmaker_consensus, snapshot_market_metrics,
)


def _snap(book="book_a", time="2026-12-29T10:00:00Z", odds=(2.0, 3.4, 4.0)):
    return {"match_id": "m1", "bookmaker": book, "market": "1x2",
            "phase": "observed", "captured_at_utc": time,
            "selections": ["H", "D", "A"], "odds": list(odds)}


def test_snapshot_metrics_calculate_overround_and_proportional_no_vig():
    result = snapshot_market_metrics(_snap())
    assert result["de_vig_method"] == "proportional"
    assert result["overround"] > 0
    assert sum(x["proportional_no_vig_probability"]
               for x in result["selections"].values()) == pytest.approx(1.0)


def test_movement_compares_selection_aligned_probabilities_and_margin():
    first = _snap(odds=(2.0, 3.4, 4.0))
    last = _snap(time="2026-12-29T14:00:00Z", odds=(1.8, 3.6, 4.5))
    result = compare_market_snapshots(first, last)
    assert result["selection_changes"]["H"]["odds_absolute_change"] == pytest.approx(-0.2)
    assert result["selection_changes"]["H"]["no_vig_probability_change"] > 0
    assert result["last_captured_at_utc"] > result["first_captured_at_utc"]


def test_movement_rejects_line_or_selection_set_change():
    first = _snap()
    last = _snap(time="2026-12-29T14:00:00Z")
    last["selections"] = ["H", "D", "A", "EXTRA"]
    last["odds"].append(8.0)
    with pytest.raises(ValueError, match="selection/handicap"):
        compare_market_snapshots(first, last)


def test_consensus_measures_bookmaker_dispersion_on_matched_cohort():
    a = _snap("book_a")
    b = _snap("book_b", odds=(1.9, 3.5, 4.2))
    result = cross_bookmaker_consensus([a, b])
    assert result["bookmaker_count"] == 2
    assert result["selection_dispersion"]["H"]["population_stddev"] > 0


def test_consensus_rejects_different_capture_times():
    with pytest.raises(ValueError, match="captured_at_utc"):
        cross_bookmaker_consensus([
            _snap("book_a"),
            _snap("book_b", time="2026-12-29T10:05:00Z"),
        ])


def test_two_way_totals_market_uses_same_generic_de_vig_math():
    snap = {"match_id": "m1", "bookmaker": "book_a", "market": "totals",
            "captured_at_utc": "2026-12-29T10:00:00Z",
            "selections": ["OVER@2.5", "UNDER@2.5"], "odds": [1.91, 1.95]}
    result = snapshot_market_metrics(snap)
    assert len(result["selections"]) == 2
    assert result["overround"] > 0

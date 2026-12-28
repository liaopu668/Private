import pytest

from football_agi.handicap_totals import (
    compare_handicap_totals_snapshots, settlement_probabilities,
)


def _matrix():
    # Uniform 3x3 score mass: every score from 0-0 to 2-2 has probability 1/9.
    return [[1 / 9] * 3 for _ in range(3)]


def test_over_2_5_settlement_has_win_push_loss_mass():
    result = settlement_probabilities(_matrix(), "totals", "OVER", 2.5)
    assert result["probabilities"]["full_win"] == pytest.approx(3 / 9)
    assert result["probabilities"]["push"] == pytest.approx(0)
    assert result["probabilities"]["full_loss"] == pytest.approx(6 / 9)
    assert result["probability_sum"] == pytest.approx(1)


def test_over_2_75_quarter_line_splits_into_two_halves():
    result = settlement_probabilities(_matrix(), "totals", "OVER", 2.75)
    assert result["line_components"] == [2.5, 3.0]
    assert result["probabilities"]["half_win"] == pytest.approx(1 / 9)
    assert result["probabilities"]["full_win"] == pytest.approx(2 / 9)
    assert result["probabilities"]["full_loss"] == pytest.approx(6 / 9)


def test_under_2_25_quarter_line_handles_half_loss():
    result = settlement_probabilities(_matrix(), "totals", "UNDER", 2.25)
    assert result["line_components"] == [2.0, 2.5]
    assert result["probabilities"]["half_loss"] == pytest.approx(2 / 9)
    assert result["probability_sum"] == pytest.approx(1)


def test_asian_handicap_home_minus_quarter_line():
    result = settlement_probabilities(_matrix(), "asian_handicap", "HOME", -0.25)
    assert result["line_components"] == [-0.5, 0.0]
    assert result["probabilities"]["half_loss"] > 0
    assert result["probabilities"]["half_win"] > 0
    assert result["probability_sum"] == pytest.approx(1)


def test_rejects_invalid_score_matrix_and_line():
    with pytest.raises(ValueError, match="square"):
        settlement_probabilities([[1, 0]], "totals", "OVER", 2.5)
    with pytest.raises(ValueError, match="quarter-goal"):
        settlement_probabilities(_matrix(), "totals", "OVER", 2.3)


def test_line_movement_and_odds_movement_are_reported_separately():
    first = {"match_id": "m1", "bookmaker": "b1", "market": "totals",
             "captured_at_utc": "2026-12-28T08:00:00Z",
             "selections": ["OVER@2.5", "UNDER@2.5"], "odds": [1.9, 1.9]}
    last = {"match_id": "m1", "bookmaker": "b1", "market": "totals",
            "captured_at_utc": "2026-12-28T09:00:00Z",
            "selections": ["OVER@2.75", "UNDER@2.75"], "odds": [1.95, 1.85]}
    result = compare_handicap_totals_snapshots(first, last)
    assert result["line_movement"]["OVER"]["line_set_changed"]
    assert result["line_movement"]["OVER"]["matched_line_price_changes"] == {}


def test_matched_line_odds_change_does_not_count_as_line_movement():
    first = {"match_id": "m1", "bookmaker": "b1", "market": "asian_handicap",
             "selections": ["HOME@-0.5", "AWAY@0.5"], "odds": [1.9, 1.95]}
    last = {"match_id": "m1", "bookmaker": "b1", "market": "asian_handicap",
            "selections": ["HOME@-0.5", "AWAY@0.5"], "odds": [1.8, 2.05]}
    result = compare_handicap_totals_snapshots(first, last)
    assert not result["line_movement"]["HOME"]["line_set_changed"]
    assert result["line_movement"]["HOME"]["matched_line_price_changes"]["-0.5"]["odds_absolute_change"] == pytest.approx(-0.1)


def test_rejects_incompatible_market_or_selection_side():
    snap = {"match_id": "m1", "bookmaker": "b1", "market": "totals",
            "selections": ["OVER@2.5", "UNDER@2.5"], "odds": [1.9, 1.9]}
    other = dict(snap, selections=["HOME@-0.5", "AWAY@0.5"])
    with pytest.raises(ValueError, match="same market sides"):
        compare_handicap_totals_snapshots(snap, other)

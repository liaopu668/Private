import pytest

from football_agi.cross_market import build_cross_market_features


def _rows():
    rows = []
    def add(market, stamp, selections, odds):
        for selection, price in zip(selections, odds):
            rows.append({"match_id": "m1", "bookmaker": "bk1", "market": market,
                         "phase": "observed", "captured_at_utc": stamp,
                         "selection": selection, "decimal_odds": price})
    add("1x2", "2026-12-28T08:00:00Z", ["H", "D", "A"], [2.0, 3.4, 4.0])
    add("asian_handicap", "2026-12-28T08:01:00Z",
        ["HOME@-0.5", "AWAY@0.5"], [1.9, 1.95])
    add("totals", "2026-12-28T08:02:00Z",
        ["OVER@2.5", "UNDER@2.5"], [1.91, 1.95])
    return rows


def test_aligns_three_markets_same_match_book_and_nearby_times():
    result = build_cross_market_features(
        _rows(), {"m1": "2026-12-28T10:00:00Z"}, max_skew_seconds=180)
    assert len(result["features"]) == 1
    feature = result["features"][0]
    assert set(feature["markets"]) == {"1x2", "asian_handicap", "totals"}
    assert feature["max_market_time_skew_seconds"] == 120
    assert feature["markets"]["1x2"]["selections"]["H"]["proportional_no_vig_probability"] > 0


def test_missing_market_is_reported_not_imputed():
    rows = [x for x in _rows() if x["market"] != "totals"]
    result = build_cross_market_features(rows, {"m1": "2026-12-28T10:00:00Z"})
    assert result["features"] == []
    assert result["exclusions"][0]["missing_markets"] == ["totals"]


def test_post_kickoff_rows_are_excluded():
    rows = _rows()
    rows.append({"match_id": "m1", "bookmaker": "bk1", "market": "totals",
                 "captured_at_utc": "2026-12-28T10:01:00Z",
                 "selection": "OVER@2.5", "decimal_odds": 1.9})
    result = build_cross_market_features(rows, {"m1": "2026-12-28T10:00:00Z"})
    assert any(x["code"] == "post_kickoff_excluded" for x in result["issues"])


def test_different_bookmakers_are_never_joined():
    rows = _rows()
    for row in list(rows):
        if row["market"] == "totals":
            row["bookmaker"] = "other_book"
    result = build_cross_market_features(rows, {"m1": "2026-12-28T10:00:00Z"})
    assert result["features"] == []
    assert result["exclusions"][0]["missing_markets"] == ["totals"]


def test_rejects_naive_timestamps_and_negative_tolerance():
    rows = _rows()
    rows[0]["captured_at_utc"] = "2026-12-28T08:00:00"
    result = build_cross_market_features(rows, {"m1": "2026-12-28T10:00:00Z"})
    assert any(x["code"] == "invalid_observation" for x in result["issues"])
    with pytest.raises(ValueError, match="non-negative"):
        build_cross_market_features(_rows(), {"m1": "2026-12-28T10:00:00Z"}, -1)


def test_excludes_market_snapshot_outside_skew_window():
    rows = _rows()
    rows[-1]["captured_at_utc"] = "2026-12-28T08:20:00Z"
    result = build_cross_market_features(rows, {"m1": "2026-12-28T10:00:00Z"},
                                         max_skew_seconds=300)
    assert result["features"] == []
    assert "totals" in result["exclusions"][0]["missing_markets"]


def test_uses_latest_1x2_snapshot_as_single_anchor():
    rows = _rows()
    rows.extend([
        {"match_id": "m1", "bookmaker": "bk1", "market": "1x2",
         "phase": "observed", "captured_at_utc": "2026-12-28T08:10:00Z",
         "selection": "H", "decimal_odds": 1.95},
        {"match_id": "m1", "bookmaker": "bk1", "market": "1x2",
         "phase": "observed", "captured_at_utc": "2026-12-28T08:10:00Z",
         "selection": "D", "decimal_odds": 3.5},
        {"match_id": "m1", "bookmaker": "bk1", "market": "1x2",
         "phase": "observed", "captured_at_utc": "2026-12-28T08:10:00Z",
         "selection": "A", "decimal_odds": 4.1},
    ])
    # The older AH/totals snapshots are 9 and 8 minutes from the latest anchor.
    # Use an explicit 10-minute tolerance rather than silently widening the default.
    result = build_cross_market_features(
        rows, {"m1": "2026-12-28T10:00:00Z"}, max_skew_seconds=600)
    assert len(result["features"]) == 1
    assert result["features"][0]["anchor_at_utc"] == "2026-12-28T08:10:00Z"

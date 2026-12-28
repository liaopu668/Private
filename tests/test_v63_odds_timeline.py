from football_agi.odds_timeline import build_market_timelines


def _row(stamp, selection="H", price=2.0, bookmaker="book_a", market="1x2"):
    return {"match_id": "m1", "captured_at_utc": stamp, "bookmaker": bookmaker,
            "market": market, "selection": selection, "decimal_odds": price,
            "phase": "observed", "source_id": "test-provider"}


def test_timeline_retains_all_times_and_derives_pre_kickoff_proxies():
    rows = [
        _row("2026-12-29T08:00:00Z", "H", 2.2),
        _row("2026-12-29T08:00:00Z", "D", 3.2),
        _row("2026-12-29T14:30:00Z", "H", 2.0),
        _row("2026-12-29T14:30:00Z", "D", 3.3),
        _row("2026-12-29T14:55:00Z", "H", 1.9),
    ]
    result = build_market_timelines(rows, {"m1": "2026-12-29T15:00:00Z"})
    item = result["timelines"][0]
    assert item["observation_count"] == 3
    assert item["first_observed_proxy"]["captured_at_utc"] == "2026-12-29T08:00:00Z"
    assert item["last_pre_kickoff_proxy"]["captured_at_utc"] == "2026-12-29T14:55:00Z"
    assert item["near_kickoff_last_observed_proxy"]["captured_at_utc"] == "2026-12-29T14:55:00Z"
    assert "not official bookmaker opening" in item["phase_semantics"]["first_observed_proxy"]


def test_timeline_distinguishes_pre_kickoff_and_after_kickoff_observations():
    result = build_market_timelines([
        _row("2026-12-29T14:59:00Z"),
        _row("2026-12-29T15:02:00Z", price=1.8),
    ], {"m1": "2026-12-29T15:00:00Z"})
    item = result["timelines"][0]
    assert item["last_pre_kickoff_proxy"]["captured_at_utc"] == "2026-12-29T14:59:00Z"
    assert item["first_in_play_observed_proxy"]["captured_at_utc"] == "2026-12-29T15:02:00Z"


def test_timeline_does_not_invent_kickoff_and_reports_missing():
    result = build_market_timelines([_row("2026-12-29T14:00:00Z")], {"m1": ""})
    assert result["timelines"] == []
    assert result["issues"][0]["code"] == "missing_internal_kickoff"


def test_timeline_rejects_naive_timestamp_and_invalid_price():
    rows = [_row("2026-12-29T14:00:00")]
    rows.append(_row("2026-12-29T14:05:00Z", price=1.0))
    result = build_market_timelines(rows, {"m1": "2026-12-29T15:00:00Z"})
    assert len(result["issues"]) == 2
    assert result["timelines"] == []


def test_timeline_quarantines_same_timestamp_selection_conflict():
    result = build_market_timelines([
        _row("2026-12-29T14:00:00Z", price=2.0),
        _row("2026-12-29T14:00:00+00:00", price=2.1),
    ], {"m1": "2026-12-29T15:00:00Z"})
    assert result["timelines"][0]["series"][0]["selections"][0]["decimal_odds"] == 2.0
    assert result["issues"][0]["code"] == "same_timestamp_selection_conflict"

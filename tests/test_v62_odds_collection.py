from football_agi.odds_collection import (
    build_event_map_candidates, build_soccer_sport_catalogue, deduplicate_observation_rows,
)


def test_sport_catalogue_keeps_soccer_keys_and_timestamp():
    rows = build_soccer_sport_catalogue([
        {"key": "soccer_epl", "title": "EPL", "active": True},
        {"key": "basketball_nba", "title": "NBA", "active": True},
        {"key": "soccer_japan_j_league", "title": "J League", "active": False},
    ], "2026-12-28T01:00:00+00:00")
    assert [r["sport_key"] for r in rows] == ["soccer_epl", "soccer_japan_j_league"]
    assert rows[0]["retrieved_at_utc"] == "2026-12-28T01:00:00Z"
    assert rows[1]["active"] is False


def test_event_mapping_candidate_requires_exact_teams_and_time_and_never_auto_approves():
    events = [{
        "id": "provider-1", "sport_key": "soccer_epl",
        "commence_time": "2026-12-29T15:00:00Z",
        "home_team": "Man Utd", "away_team": "Chelsea",
    }]
    matches = [{
        "match_id": "m-1", "league": "ENG1",
        "kickoff_utc": "2026-12-29T15:00:00Z",
        "home_team": "Manchester United", "away_team": "Chelsea",
    }]
    aliases = {"Manchester United": ["Man Utd"]}
    result = build_event_map_candidates(events, matches, aliases)
    assert result[0]["status"] == "review_required"
    assert result[0]["candidates"][0]["match_id"] == "m-1"


def test_event_mapping_ambiguous_candidate_stays_ambiguous():
    event = [{"id": "p1", "commence_time": "2026-12-29T15:00:00Z",
              "home_team": "A FC", "away_team": "B FC"}]
    matches = [
        {"match_id": "m1", "kickoff_utc": "2026-12-29T15:00:00Z",
         "home_team": "A FC", "away_team": "B FC"},
        {"match_id": "m2", "kickoff_utc": "2026-12-29T16:00:00Z",
         "home_team": "A FC", "away_team": "B FC"},
    ]
    result = build_event_map_candidates(event, matches, tolerance_hours=6)
    assert result[0]["status"] == "ambiguous"
    assert len(result[0]["candidates"]) == 2


def test_event_mapping_does_not_guess_timezone_for_date_only_fixtures():
    event = [{"id": "p1", "commence_time": "2026-12-29T15:00:00Z",
              "home_team": "A FC", "away_team": "B FC"}]
    matches = [{"match_id": "m1", "kickoff_utc": "",
                "home_team": "A FC", "away_team": "B FC"}]
    result = build_event_map_candidates(event, matches)
    assert result[0]["status"] == "unresolved"


def _row(captured, price):
    return {"match_id": "m1", "source_id": "provider", "bookmaker": "book",
            "market": "1x2", "phase": "observed", "selection": "H",
            "captured_at_utc": captured, "decimal_odds": price}


def test_snapshot_dedup_drops_only_exact_same_timestamp_same_price():
    result = deduplicate_observation_rows([
        _row("2026-12-28T10:00:00Z", 2.0),
        _row("2026-12-28T10:00:00+00:00", 2.0),
        _row("2026-12-28T10:05:00Z", 2.0),
    ])
    assert len(result["rows"]) == 2
    assert result["duplicates_dropped"] == 1
    assert result["conflicts"] == []


def test_snapshot_dedup_quarantines_conflicting_prices_at_same_timestamp():
    result = deduplicate_observation_rows([
        _row("2026-12-28T10:00:00Z", 2.0),
        _row("2026-12-28T10:00:00Z", 2.1),
    ])
    assert result["rows"] == []
    assert result["conflicts"][0]["code"] == "same_timestamp_conflicting_prices"


def test_snapshot_dedup_rejects_naive_timestamp():
    import pytest
    with pytest.raises(ValueError, match="timezone"):
        deduplicate_observation_rows([_row("2026-12-28T10:00:00", 2.0)])

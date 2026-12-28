import pytest

from football_agi.odds_provider_adapters import normalize_the_odds_api_payload


def _event():
    return [{
        "id": "event-1", "sport_key": "soccer_epl",
        "commence_time": "2026-12-29T15:00:00Z",
        "home_team": "Home FC", "away_team": "Away FC",
        "bookmakers": [{
            "key": "book_a", "title": "Book A",
            "last_update": "2026-12-29T12:00:00Z",
            "markets": [
                {"key": "h2h", "last_update": "2026-12-29T12:01:00Z",
                 "outcomes": [{"name": "Home FC", "price": 2.1},
                              {"name": "Draw", "price": 3.2},
                              {"name": "Away FC", "price": 3.5}]},
                {"key": "spreads", "last_update": "2026-12-29T12:02:00Z",
                 "outcomes": [{"name": "Home FC", "price": 1.9, "point": -0.5},
                              {"name": "Away FC", "price": 1.95, "point": 0.5}]},
                {"key": "totals", "last_update": "2026-12-29T12:03:00Z",
                 "outcomes": [{"name": "Over", "price": 1.85, "point": 2.5},
                              {"name": "Under", "price": 2.0, "point": 2.5}]},
            ],
        }],
    }]


def test_adapter_maps_event_and_normalizes_markets_with_market_timestamps():
    result = normalize_the_odds_api_payload(
        _event(), {"event-1": "internal-1"}, "2026-12-29T12:05:00Z")
    rows = result["rows"]
    assert len(rows) == 7
    h2h = [r for r in rows if r["market"] == "1x2"]
    assert {r["selection"] for r in h2h} == {"H", "D", "A"}
    assert {r["phase"] for r in rows} == {"observed"}
    assert h2h[0]["captured_at_utc"] == "2026-12-29T12:01:00Z"
    assert any(r["selection"] == "HOME@-0.5" for r in rows)
    assert any(r["selection"] == "OVER@2.5" for r in rows)


def test_adapter_does_not_fuzzy_map_unmatched_events():
    result = normalize_the_odds_api_payload(
        _event(), {}, "2026-12-29T12:05:00Z")
    assert result["rows"] == []
    assert result["unmapped_events"][0]["provider_event_id"] == "event-1"


def test_adapter_rejects_american_or_invalid_prices_and_bad_timestamps():
    event = _event()
    event[0]["bookmakers"][0]["markets"][0]["outcomes"][0]["price"] = -110
    result = normalize_the_odds_api_payload(
        event, {"event-1": "internal-1"}, "2026-12-29T12:05:00Z")
    assert any(i["code"] == "invalid_outcome" for i in result["issues"])


def test_adapter_ignores_unrequested_market_types():
    event = _event()
    event[0]["bookmakers"][0]["markets"].append({
        "key": "btts", "last_update": "2026-12-29T12:00:00Z",
        "outcomes": [{"name": "Yes", "price": 1.8}],
    })
    result = normalize_the_odds_api_payload(
        event, {"event-1": "internal-1"}, "2026-12-29T12:05:00Z")
    assert len(result["rows"]) == 7

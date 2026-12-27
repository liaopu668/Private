import pytest
from football_agi.team_names import TeamNameResolver, normalize_team_name
from football_agi.market_features import opening_to_latest
from football_agi.data_quality import audit_odds_rows

def test_team_name_unicode_and_alias_resolution():
    resolver = TeamNameResolver({"Atletico Madrid": ["Atlético Madrid", "Atletico"]})
    assert resolver.resolve("ATLÉTICO MADRID") == "Atletico Madrid"
    assert normalize_team_name("Paris Saint-Germain") == "paris saint germain"

def test_team_alias_collision_is_rejected():
    with pytest.raises(ValueError):
        TeamNameResolver({"Club A": ["Shared"], "Club B": ["Shared"]})

def test_odds_snapshots_align_by_selection_not_array_order():
    opening = {"match_id":"m1","market":"1x2","bookmaker":"bk","captured_at_utc":"2026-01-01T10:00:00Z",
               "selections":["H","D","A"],"odds":[2.0,3.0,4.0]}
    latest = {"match_id":"m1","market":"1x2","bookmaker":"bk","captured_at_utc":"2026-01-01T11:00:00Z",
              "selections":["A","H","D"],"odds":[3.8,1.9,3.2]}
    assert set(opening_to_latest(opening, latest)) == {"H","D","A"}

def test_odds_audit_rejects_capture_at_or_after_kickoff():
    rows = [{"match_id":"m1","market":"1x2","captured_at_utc":"2026-01-01T12:00:00Z",
             "kickoff_utc":"2026-01-01T12:00:00Z","bookmaker":"bk","selection":"H","decimal_odds":"2.0"}]
    result = audit_odds_rows(rows)
    assert not result["passed"]
    assert any(x["code"] == "odds_not_strictly_pre_kickoff" for x in result["issues"])

def test_odds_audit_rejects_timezone_naive_capture():
    rows = [{"match_id":"m1","market":"1x2","captured_at_utc":"2026-01-01T12:00:00",
             "bookmaker":"bk","selection":"H","decimal_odds":"2.0"}]
    assert not audit_odds_rows(rows)["passed"]

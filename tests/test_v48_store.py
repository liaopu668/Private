import sqlite3
import pytest
from football_agi.odds_store import initialize_store, import_matches, import_odds_rows, store_counts


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "football.sqlite")
    initialize_store(path)
    import_matches(path, [{
        "match_id":"m1","source_id":"openfootball_football_json","league_code":"en.1",
        "season":"2025-26","match_date":"2026-01-01","kickoff_utc":"2026-01-01T15:00:00Z",
        "home_team":"A","away_team":"B","home_goals":"","away_goals":"","status":"scheduled"
    }])
    return path


def test_odds_import_requires_explicit_licence_clearance(db):
    row = {"match_id":"m1","captured_at_utc":"2026-01-01T12:00:00Z","bookmaker":"bk",
           "market":"1x2","phase":"opening","selection":"H","decimal_odds":"2.1"}
    with pytest.raises(PermissionError):
        import_odds_rows(db,[row],"licensed_source",False)


def test_odds_import_is_idempotent_and_keeps_selections(db):
    rows = [{"match_id":"m1","captured_at_utc":"2026-01-01T12:00:00Z","bookmaker":"bk",
             "market":"1x2","phase":"opening","selection":s,"decimal_odds":p}
            for s,p in [("H","2.1"),("D","3.2"),("A","3.4")]]
    first = import_odds_rows(db,rows,"licensed_source",True)
    second = import_odds_rows(db,rows,"licensed_source",True)
    assert first == {"snapshots_inserted":1,"selections_inserted":3}
    assert second == {"snapshots_inserted":0,"selections_inserted":0}
    assert store_counts(db) == {"matches":1,"odds_snapshots":1,"odds_selections":3}


def test_odds_import_rejects_post_kickoff_capture(db):
    row = {"match_id":"m1","captured_at_utc":"2026-01-01T15:00:00Z","bookmaker":"bk",
           "market":"1x2","phase":"closing","selection":"H","decimal_odds":"2.1"}
    with pytest.raises(ValueError, match="strictly before kickoff"):
        import_odds_rows(db,[row],"licensed_source",True)


def test_odds_import_rejects_unknown_match(db):
    row = {"match_id":"missing","captured_at_utc":"2026-01-01T12:00:00Z","bookmaker":"bk",
           "market":"1x2","phase":"opening","selection":"H","decimal_odds":"2.1"}
    with pytest.raises(ValueError, match="unknown match_id"):
        import_odds_rows(db,[row],"licensed_source",True)

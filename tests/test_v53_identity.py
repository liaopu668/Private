from football_agi.match_identity import audit_match_identities, build_match_identity, enrich_match_identity
from football_agi.team_names import TeamNameResolver

def fixture(**overrides):
    row = {"match_id":"source-1","source_id":"source-a","competition_id":"JPN1",
           "league_code":"jp1","match_date":"2025-03-01","home_team":"FC Tokyo",
           "away_team":"Yokohama F. Marinos"}
    row.update(overrides)
    return row

def test_key_deterministic_independent_of_source_id():
    a = build_match_identity(fixture())
    b = build_match_identity(fixture(match_id="other", source_id="source-b"))
    assert a["match_key"] == b["match_key"]

def test_explicit_aliases_merge_but_fuzzy_names_do_not():
    resolver = TeamNameResolver({"Yokohama F. Marinos":["Yokohama FM"]})
    a = build_match_identity(fixture(away_team="Yokohama FM"), resolver)
    b = build_match_identity(fixture(away_team="Yokohama F. Marinos"), resolver)
    assert a["match_key"] == b["match_key"]
    assert build_match_identity(fixture(away_team="Yokohama Mariners"))["match_key"] != b["match_key"]

def test_unicode_and_date_are_preserved():
    a = build_match_identity(fixture(home_team="北京国安", away_team="上海海港"))
    b = build_match_identity(fixture(match_date="2025-03-02", home_team="北京国安", away_team="上海海港"))
    assert a["match_key"] != b["match_key"]

def test_duplicate_audit_does_not_drop_rows():
    report = audit_match_identities([fixture(), fixture(match_id="other", source_id="source-b")])
    assert report["rows"] == 2 and report["duplicate_fixture_count"] == 1
    assert not report["passed"]

def test_enrichment_keeps_source_identifier():
    result = enrich_match_identity(fixture())
    assert result["source_match_id"] == "source-1"
    assert result["match_id"] == "source-1" and result["match_key"].startswith("fx_")

def test_identity_audit_reports_invalid_rows_without_crashing():
    report = audit_match_identities([fixture(), fixture(match_date="not-a-date")])
    assert report["rows"] == 2
    assert len(report["invalid_rows"]) == 1
    assert not report["passed"]

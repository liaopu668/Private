from football_agi.openfootball_ingest import parse_openfootball_payload
from football_agi.data_quality import audit_match_rows, audit_odds_rows
from football_agi.training_dataset import build_1x2_training_rows


def test_openfootball_import_does_not_invent_kickoff():
    payload = {"matches": [{"date": "2026-08-01", "team1": "A", "team2": "B",
                            "score": {"ft": [2, 1]}}]}
    rows = parse_openfootball_payload(payload, "en.1", "2026-27")
    assert rows[0]["status"] == "finished"
    assert rows[0]["kickoff_utc"] == ""
    assert rows[0]["kickoff_time_known"] == "false"


def test_match_quality_audit():
    rows = [{"match_id": "m1", "league_code": "ENG1", "match_date": "2026-01-01",
             "home_team": "A", "away_team": "B", "status": "finished",
             "home_goals": 1, "away_goals": 0, "kickoff_utc": ""}]
    assert audit_match_rows(rows)["passed"]


def test_odds_audit_rejects_invalid_price():
    rows = [{"match_id": "m1", "market": "1x2", "captured_at_utc": "2026-01-01T10:00:00Z",
             "bookmaker": "X", "selection": "H", "decimal_odds": "1.0"}]
    assert not audit_odds_rows(rows)["passed"]


def test_training_features_use_only_prior_matches():
    matches = []
    for i in range(4):
        matches.append({"match_id": f"m{i}", "match_date": f"2026-01-0{i+1}",
                        "home_team": "A", "away_team": f"B{i}", "home_goals": 2,
                        "away_goals": 0, "status": "finished"})
    matches.append({"match_id": "target", "match_date": "2026-01-05",
                    "home_team": "A", "away_team": "B0", "home_goals": 0,
                    "away_goals": 1, "status": "finished"})
    matches.append({"match_id": "b0-2", "match_date": "2026-01-04",
                    "home_team": "B0", "away_team": "A", "home_goals": 0,
                    "away_goals": 1, "status": "finished"})
    rows = build_1x2_training_rows(matches, min_prior_matches=1)
    target = next(row for row in rows if row["match_id"] == "target")
    assert target["home_prior_games"] == 5
    assert target["away_prior_games"] == 2


def test_training_features_exclude_same_day_results():
    matches = [
        {"match_id": "a1", "match_date": "2026-01-01", "home_team": "A", "away_team": "X",
         "home_goals": 2, "away_goals": 0, "status": "finished"},
        {"match_id": "a2", "match_date": "2026-01-02", "home_team": "A", "away_team": "Y",
         "home_goals": 1, "away_goals": 0, "status": "finished"},
        {"match_id": "a3", "match_date": "2026-01-03", "home_team": "A", "away_team": "Z",
         "home_goals": 3, "away_goals": 0, "status": "finished"},
        {"match_id": "same-day-1", "match_date": "2026-01-04", "home_team": "A", "away_team": "Q",
         "home_goals": 5, "away_goals": 0, "status": "finished"},
        {"match_id": "same-day-2", "match_date": "2026-01-04", "home_team": "A", "away_team": "R",
         "home_goals": 0, "away_goals": 0, "status": "finished"}
    ]
    matches.extend([
        {"match_id": "q-prior", "match_date": "2026-01-01", "home_team": "Q", "away_team": "P",
         "home_goals": 1, "away_goals": 0, "status": "finished"},
        {"match_id": "r-prior", "match_date": "2026-01-02", "home_team": "R", "away_team": "S",
         "home_goals": 0, "away_goals": 0, "status": "finished"},
    ])
    rows = build_1x2_training_rows(matches, min_prior_matches=1)
    same_day = [row for row in rows if row["match_date"] == "2026-01-04"]
    assert len(same_day) == 2
    assert all(row["home_prior_games"] == 3 for row in same_day)


def test_match_audit_detects_duplicate_fixture_and_bad_dates_and_status():
    rows = [
        {"match_id": "m1", "league_code": "ENG1", "match_date": "2026-01-01",
         "home_team": "A", "away_team": "B", "status": "finished",
         "home_goals": "2", "away_goals": "1", "kickoff_utc": ""},
        {"match_id": "m2", "league_code": "ENG1", "match_date": "2026-01-01",
         "home_team": "A", "away_team": "B", "status": "finished",
         "home_goals": "1", "away_goals": "0", "kickoff_utc": ""},
        {"match_id": "m3", "league_code": "ENG1", "match_date": "2026-02-30",
         "home_team": "C", "away_team": "D", "status": "mystery",
         "home_goals": "", "away_goals": "", "kickoff_utc": ""},
    ]
    result = audit_match_rows(rows)
    codes = {issue["code"] for issue in result["issues"]}
    assert {"duplicate_fixture", "invalid_match_date", "unknown_match_status"} <= codes
    assert not result["passed"]


def test_match_coverage_reports_league_season_date_span():
    from football_agi.data_quality import summarize_match_coverage
    rows = [
        {"league_code": "ENG1", "season": "2025-26", "match_date": "2025-08-10",
         "home_team": "A", "away_team": "B", "status": "finished"},
        {"league_code": "ENG1", "season": "2025-26", "match_date": "2025-08-17",
         "home_team": "C", "away_team": "D", "status": "scheduled"},
    ]
    result = summarize_match_coverage(rows)
    assert result[0]["finished_matches"] == 1
    assert result[0]["unique_teams"] == 4
    assert result[0]["date_start"] == "2025-08-10"
    assert result[0]["date_end"] == "2025-08-17"
    assert result[0]["expected_matches"] is None
    assert result[0]["coverage_ratio"] is None
    assert result[0]["matches_without_round_label"] == 2
    configured = summarize_match_coverage(rows, {"competitions": [
        {"competition_id": "ENG1", "expected_matches_by_season": {"2025-26": 380},
         "expected_teams_by_season": {"2025-26": 4}}
    ]})
    assert configured[0]["coverage_ratio"] == 1 / 380
    assert configured[0]["expected_teams"] == 4
    assert configured[0]["team_count_complete"]

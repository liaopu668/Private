from football_agi.openfootball_uefa import parse_uefa_champions_league
from football_agi.data_quality import audit_match_rows


def test_uefa_parser_preserves_stage_country_codes_and_local_time():
    source = """= UEFA Champions League 2025/26

# Teams      36
# Matches    189

▪ League, Matchday 1
  Tue Sep 16 2025
    18:45  Athletic Club (ESP)     v Arsenal FC (ENG)         0-2 (0-0)
  Tue Mar 10
    21:00  Juventus FC (ITA) v Galatasaray SK (TUR) 3-2 a.e.t. (3-0, 1-0)
  Sat May 30
    18:00  Paris Saint-Germain FC (FRA) v Arsenal FC (ENG) 4-3 pen. 1-1 a.e.t. (1-1, 0-1)
"""
    rows, meta = parse_uefa_champions_league(source, "2025-26")
    assert meta == {"source_expected_matches": 189, "source_expected_teams": 36}
    assert rows[0]["home_team"] == "Athletic Club"
    assert rows[0]["home_country_code"] == "ESP"
    assert rows[0]["away_team"] == "Arsenal FC"
    assert rows[0]["status"] == "finished"
    assert rows[0]["home_goals"] == 0 and rows[0]["away_goals"] == 2
    assert rows[1]["match_date"] == "2026-03-10"
    assert rows[1]["status"] == "finished_extra_time"
    assert rows[1]["home_goals"] == "" and rows[1]["away_goals"] == ""
    assert rows[2]["status"] == "finished_penalties"
    assert rows[2]["penalty_home_goals"] == 4
    assert rows[2]["penalty_away_goals"] == 3
    assert all(row["kickoff_utc"] == "" for row in rows)
    assert audit_match_rows(rows)["passed"]

def test_uefa_coverage_counts_extra_time_and_penalties_but_separates_90m_targets():
    from football_agi.data_quality import summarize_match_coverage
    rows, _ = parse_uefa_champions_league("""= UEFA Champions League 2025/26
# Teams 2
# Matches 3
  Tue Sep 16 2025
    18:45 Club A (AAA) v Club B (BBB) 1-0 (0-0)
  Tue Mar 10
    21:00 Club B (BBB) v Club A (AAA) 2-1 a.e.t. (1-0, 1-1)
  Sat May 30
    18:00 Club A (AAA) v Club B (BBB) 4-3 pen. 1-1 a.e.t. (1-1, 0-1)
""", "2025-26")
    summary = summarize_match_coverage(rows, {"competitions": [
        {"competition_id": "UEFA_CL", "expected_matches_by_season": {"2025-26": 3}}
    ]})[0]
    assert summary["completed_results"] == 3
    assert summary["regular_time_eligible_results"] == 1
    assert summary["coverage_ratio"] == 1.0

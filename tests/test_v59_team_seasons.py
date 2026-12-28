import csv
import json

from scripts.audit_team_seasons import audit_team_seasons


def test_team_season_audit_uses_explicit_aliases_and_filename_season(tmp_path):
    data = tmp_path / "staging"
    data.mkdir()
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"teams": {"Manchester United": ["Man Utd"]}}', encoding="utf-8")
    path = data / "eng1_2021-22.csv"
    fields = ["competition_id", "home_team", "away_team", "status", "match_date"]
    rows = [
        {"competition_id": "ENG1", "home_team": "Man Utd", "away_team": "Arsenal",
         "status": "finished", "match_date": "2021-08-14"},
        {"competition_id": "ENG1", "home_team": "Arsenal", "away_team": "Man Utd",
         "status": "scheduled", "match_date": "2022-01-02"},
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report = audit_team_seasons(data, aliases)
    united = next(x for x in report["team_records"] if x["canonical_name"] == "Manchester United")
    assert united["season"] == "2021-22"
    assert united["appearances"] == 2
    assert united["home_appearances"] == 1
    assert united["away_appearances"] == 1
    assert united["observed_names"] == ["Man Utd"]
    assert report["promotion_policy"].startswith("no promotion")

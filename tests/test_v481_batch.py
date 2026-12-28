from football_agi.openfootball_batch import build_season_url, import_competitions
import pytest


def test_build_url_rejects_unofficial_host():
    with pytest.raises(ValueError):
        build_season_url("https://example.com", "2025-26", "en.1")


def test_batch_import_records_success_and_failure():
    catalog = {"base_url":"https://raw.githubusercontent.com/openfootball/football.json/master",
               "source_id":"openfootball_football_json",
               "competitions":[{"competition_id":"ENG1","openfootball_file":"en.1"},
                               {"competition_id":"BAD","openfootball_file":"bad"}]}
    def fake_fetch(url):
        if url.endswith("/bad.json"):
            raise FileNotFoundError("not found")
        return {"matches":[{"date":"2025-08-01","team1":"A","team2":"B","score":{"ft":[1,0]}}]}
    rows, report = import_competitions(catalog, ["2025-26"], fetcher=fake_fetch)
    assert len(rows) == 1
    assert rows[0]["competition_id"] == "ENG1"
    assert report["files_imported"] == 1
    assert report["files_failed"] == 1

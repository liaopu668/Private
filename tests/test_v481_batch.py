from football_agi.openfootball_batch import build_competition_url, build_season_url, import_competitions
from football_agi.openfootball_world_txt import parse_football_txt
import pytest

def test_build_url_rejects_unofficial_host():
    with pytest.raises(ValueError):
        build_season_url("https://example.com", "2025-26", "en.1")

def test_batch_import_records_success_and_failure():
    catalog={"base_url":"https://raw.githubusercontent.com/openfootball/football.json/master",
        "source_id":"openfootball_football_json","competitions":[
        {"competition_id":"ENG1","openfootball_file":"en.1"},
        {"competition_id":"BAD","openfootball_file":"bad"}]}
    def fake_fetch(url):
        if url.endswith("/bad.json"): raise FileNotFoundError("not found")
        return {"matches":[{"date":"2025-08-01","team1":"A","team2":"B","score":{"ft":[1,0]}}]}
    rows, report=import_competitions(catalog,["2025-26"],fetcher=fake_fetch)
    assert len(rows)==1 and rows[0]["competition_id"]=="ENG1"
    assert report["files_imported"]==1 and report["files_failed"]==1

def test_world_txt_parser_preserves_dates_local_time_and_postponed():
    payload="""= China | Super League 2025

▪ Matchday 1
  Sat Feb 22 2025
    19:35  Chengdu Rongcheng       v Wuhan Three Towns        1-0 (0-0)
    20:00  Shanghai Shenhua        v Changchun Yatai          2-1 (1-1)
  Sun Feb 23
    15:30  Qingdao Hainiu          v Qingdao West Coast       2-2 (2-1)
           Beijing Guoan           v Henan FC                 [postponed]
           Yunnan Yukun            v Zhejiang Professional
"""
    rows=parse_football_txt(payload,"cn1","2025")
    assert len(rows)==5
    assert rows[0]["home_team"]=="Chengdu Rongcheng"
    assert rows[0]["home_goals"]==1 and rows[0]["away_goals"]==0
    assert rows[0]["local_time"]=="19:35" and rows[0]["kickoff_utc"]==""
    assert rows[2]["match_date"]=="2025-02-23"
    assert rows[0]["round"]=="Matchday 1"
    assert rows[3]["status"]=="postponed" and rows[4]["status"]=="scheduled"

def test_world_txt_url_builder_requires_official_repo():
    c={"format":"football_txt","base_url":"https://example.com","path_template":"asia/china/{season}_cn1.txt"}
    with pytest.raises(ValueError): build_competition_url({},c,"2025")

def test_world_txt_batch_import_uses_text_parser():
    catalog={"competitions":[{"competition_id":"CSL1","format":"football_txt",
        "source_id":"openfootball_world","base_url":"https://raw.githubusercontent.com/openfootball/world/master",
        "path_template":"asia/china/{season}_cn1.txt","openfootball_file":"cn1"}]}
    text="""= China | Super League 2025
  Sat Feb 22 2025
    19:35  Home Club               v Away Club                 2-1
"""
    rows,report=import_competitions(catalog,["2025"],text_fetcher=lambda url:text)
    assert len(rows)==1 and rows[0]["source_id"]=="openfootball_world"
    assert rows[0]["status"]=="finished" and report["files_imported"]==1

def test_json_score_array_is_supported():
    from football_agi.openfootball_ingest import parse_openfootball_payload
    payload={"matches":[{"date":"2025-02-15","team1":"A","team2":"B","score":[0,0]}]}
    row=parse_openfootball_payload(payload,"jp1","2025")[0]
    assert row["status"]=="finished" and row["home_goals"]==0 and row["away_goals"]==0

def test_uefa_competition_url_and_batch_import():
    catalog={"competitions":[{"competition_id":"UEFA_CL","format":"football_uefa_txt",
        "source_id":"openfootball_champions_league","openfootball_file":"cl",
        "base_url":"https://raw.githubusercontent.com/openfootball/champions-league/master",
        "path_template":"{season}/cl.txt"}]}
    url=build_competition_url(catalog,catalog["competitions"][0],"2025-26")
    assert url.endswith("/2025-26/cl.txt")
    payload="""= UEFA Champions League 2025/26
# Teams 36
# Matches 189
  Tue Sep 16 2025
    18:45 Athletic Club (ESP) v Arsenal FC (ENG) 0-2 (0-0)
"""
    rows,report=import_competitions(catalog,["2025-26"],uefa_text_fetcher=lambda url:payload)
    assert len(rows)==1 and rows[0]["competition_id"]=="UEFA_CL"
    assert report["items"][0]["source_expected_matches"]==189

def test_batch_import_skips_unverified_season_without_network_request():
    catalog={"competitions":[{"competition_id":"UEFA_CL","format":"football_uefa_txt",
        "source_id":"openfootball_champions_league","openfootball_file":"cl",
        "verified_seasons":["2025-26"],
        "base_url":"https://raw.githubusercontent.com/openfootball/champions-league/master",
        "path_template":"{season}/cl.txt"}]}
    calls=[]
    def fake_fetch(url):
        calls.append(url)
        return """= UEFA Champions League 2025/26
  Tue Sep 16 2025
    18:45 Athletic Club (ESP) v Arsenal FC (ENG) 0-2 (0-0)
"""
    rows, report = import_competitions(catalog, ["2025-26", "2026-27"],
        uefa_text_fetcher=fake_fetch)
    assert len(rows) == 1
    assert len(calls) == 1
    assert report["items"][1]["status"] == "skipped_unverified_season"
    assert report["files_failed"] == 0

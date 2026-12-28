import csv
import json
from pathlib import Path

from football_agi.data_quality import audit_match_rows, summarize_match_coverage
from football_agi.match_identity import audit_match_identities

ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_v55_historical_european_staging_integrity_and_coverage():
    catalog = json.loads((ROOT / "data/competition_catalog.json").read_text(encoding="utf-8"))
    cases = [
        ("ENG1", "2021-22", "eng1_2021-22.csv", 380, 380, 20),
        ("GER1", "2021-22", "ger1_2021-22.csv", 306, 306, 18),
        ("ESP1", "2021-22", "esp1_2021-22.csv", 380, 380, 20),
        ("ITA1", "2021-22", "ita1_2021-22.csv", 380, 380, 20),
        ("FRA1", "2021-22", "fra1_2021-22.csv", 380, 380, 20),
        ("ENG1", "2022-23", "eng1_2022-23.csv", 380, 380, 20),
        ("GER1", "2022-23", "ger1_2022-23.csv", 306, 306, 18),
        ("ESP1", "2022-23", "esp1_2022-23.csv", 380, 380, 20),
        ("ITA1", "2022-23", "ita1_2022-23.csv", 380, 380, 20),
        ("FRA1", "2022-23", "fra1_2022-23.csv", 380, 380, 20),
        ("ENG1", "2023-24", "eng1_2023-24.csv", 380, 380, 20),
        ("GER1", "2023-24", "ger1_2023-24.csv", 306, 306, 18),
        ("ESP1", "2023-24", "esp1_2023-24.csv", 380, 380, 20),
        ("ITA1", "2023-24", "ita1_2023-24.csv", 380, 380, 20),
        ("FRA1", "2023-24", "fra1_2023-24.csv", 306, 306, 18),
        ("ENG1", "2024-25", "eng1_2024-25.csv", 380, 380, 20),
        ("GER1", "2024-25", "ger1_2024-25.csv", 306, 306, 18),
        ("ESP1", "2024-25", "esp1_2024-25.csv", 380, 380, 20),
        ("ITA1", "2024-25", "ita1_2024-25.csv", 380, 370, 20),
        ("FRA1", "2024-25", "fra1_2024-25.csv", 306, 306, 18),
    ]
    for competition, season, filename, total, finished, teams in cases:
        rows = _read(ROOT / "data/staging/europe" / filename)
        assert len(rows) == total, filename
        assert sum(r["status"] == "finished" for r in rows) == finished, filename
        assert len({t for r in rows for t in (r["home_team"], r["away_team"])}) == teams, filename
        assert all(not r["kickoff_utc"] for r in rows), filename
        assert audit_match_rows(rows)["passed"], filename
        assert audit_match_identities(rows)["passed"], filename
        coverage = summarize_match_coverage(rows, catalog)[0]
        assert coverage["expected_matches"] == total, filename
        assert coverage["unique_teams"] == teams, filename
        assert coverage["completed_results"] == finished, filename

    ucl_cases = [
        ("2021-22", 125, 123, 2, 0, 32),
        ("2022-23", 125, 125, 0, 0, 32),
        ("2023-24", 125, 122, 0, 3, 32),
        ("2024-25", 189, 187, 0, 2, 36),
    ]
    for season, total, regular, extra, penalties, teams in ucl_cases:
        filename = f"uefa_cl_{season}.csv"
        rows = _read(ROOT / "data/staging/europe" / filename)
        assert len(rows) == total
        assert sum(r["status"] == "finished" for r in rows) == regular
        assert sum(r["status"] == "finished_extra_time" for r in rows) == extra
        assert sum(r["status"] == "finished_penalties" for r in rows) == penalties
        assert len({t for r in rows for t in (r["home_team"], r["away_team"])}) == teams
        assert all(not r["kickoff_utc"] for r in rows)
        assert audit_match_rows(rows)["passed"]
        assert audit_match_identities(rows)["passed"]
        coverage = summarize_match_coverage(rows, catalog)[0]
        assert coverage["expected_matches"] == total
        assert coverage["regular_time_eligible_results"] == regular
        assert coverage["extra_time_results"] == extra
        assert coverage["penalty_results"] == penalties


def test_v55_historical_import_report_matches_staged_inventory():
    report = json.loads(
        (ROOT / "data/staging/europe/european_historical_2021_2025_import_report.json")
        .read_text(encoding="utf-8")
    )
    assert report["summary"]["dataset_files"] == 24
    assert report["summary"]["league_fixture_rows"] == 7156
    assert report["summary"]["ucl_fixture_rows"] == 564
    assert report["summary"]["fixture_rows"] == 7720
    assert report["summary"]["league_full_time_results"] == 7146
    assert report["summary"]["ucl_regular_time_results"] == 557
    assert report["summary"]["ucl_extra_time_decisions"] == 2
    assert report["summary"]["ucl_penalty_decisions"] == 5
    for item in report["datasets"]:
        assert item["source_blob_sha"]
        assert (ROOT / item["staged_path"]).is_file()

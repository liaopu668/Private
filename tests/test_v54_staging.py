import csv
import json
from pathlib import Path

from football_agi.data_quality import audit_match_rows, summarize_match_coverage
from football_agi.match_identity import audit_match_identities

ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_v54_staged_european_data_integrity_and_coverage():
    catalog = json.loads((ROOT / "data/competition_catalog.json").read_text(encoding="utf-8"))
    cases = [
        ("ENG1", "2025-26", "eng1_2025-26.csv", 380, 380, 0, 20),
        ("ENG1", "2026-27", "eng1_2026-27.csv", 380, 50, 330, 20),
        ("GER1", "2025-26", "ger1_2025-26.csv", 306, 306, 0, 18),
        ("GER1", "2026-27", "ger1_2026-27.csv", 306, 36, 270, 18),
        ("ESP1", "2025-26", "esp1_2025-26.csv", 380, 380, 0, 20),
        ("ESP1", "2026-27", "esp1_2026-27.csv", 380, 69, 311, 20),
        ("ITA1", "2025-26", "ita1_2025-26.csv", 380, 380, 0, 20),
        ("ITA1", "2026-27", "ita1_2026-27.csv", 380, 50, 330, 20),
        ("FRA1", "2025-26", "fra1_2025-26.csv", 306, 305, 1, 18),
        ("FRA1", "2026-27", "fra1_2026-27.csv", 306, 45, 261, 18),
        ("UEFA_CL", "2025-26", "uefa_cl_2025-26.csv", 189, 186, 0, 36),
    ]
    for competition, season, filename, total, finished, scheduled, teams in cases:
        rows = _read(ROOT / "data/staging/europe" / filename)
        assert len(rows) == total
        assert sum(r["status"] == "finished" for r in rows) == finished
        assert sum(r["status"] == "scheduled" for r in rows) == scheduled
        assert len({t for r in rows for t in (r["home_team"], r["away_team"])}) == teams
        assert all(not r["kickoff_utc"] for r in rows)
        assert audit_match_rows(rows)["passed"]
        assert audit_match_identities(rows)["passed"]
        coverage = summarize_match_coverage(rows, catalog)[0]
        assert coverage["expected_matches"] == total
        assert coverage["unique_teams"] == teams
        if competition == "UEFA_CL":
            assert coverage["extra_time_results"] == 2
            assert coverage["penalty_results"] == 1
            assert coverage["regular_time_eligible_results"] == 186
            assert coverage["coverage_ratio"] == 1.0

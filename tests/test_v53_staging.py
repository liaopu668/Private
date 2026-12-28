import csv
import json
from pathlib import Path

from football_agi.data_quality import audit_match_rows, summarize_match_coverage
from football_agi.match_identity import audit_match_identities
from football_agi.team_names import TeamNameResolver


ROOT = Path(__file__).resolve().parents[1]


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_staged_2025_asian_datasets_have_expected_counts_and_clean_identity():
    catalog = json.loads((ROOT / "data/competition_catalog.json").read_text(encoding="utf-8"))
    resolver = TeamNameResolver.from_json(ROOT / "data/team_aliases.json")
    cases = [
        ("CSL1", "data/staging/openfootball_world_csl1_2025.csv", 240, 79, 160, 1),
        ("JPN1", "data/staging/openfootball_world_jpn1_2025.csv", 380, 136, 244, 0),
    ]
    for competition, relative, total, finished, scheduled, postponed in cases:
        rows = read_rows(ROOT / relative)
        assert len(rows) == total
        assert sum(row["status"] == "finished" for row in rows) == finished
        assert sum(row["status"] == "scheduled" for row in rows) == scheduled
        assert sum(row["status"] == "postponed" for row in rows) == postponed
        assert all(row["kickoff_utc"] == "" for row in rows)
        assert all(row["kickoff_time_known"] == "false" for row in rows)
        assert audit_match_rows(rows)["passed"]
        identity = audit_match_identities(rows, resolver)
        assert identity["passed"]
        assert identity["unique_match_keys"] == total
        coverage = summarize_match_coverage(rows, catalog)[0]
        assert coverage["expected_matches"] == total
        assert coverage["coverage_ratio"] == finished / total
        assert coverage["reported_rounds"] == (30 if competition == "CSL1" else 38)

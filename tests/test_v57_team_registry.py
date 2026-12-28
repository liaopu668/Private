import csv
import json

from scripts.audit_team_registry import scan_team_names


def test_registry_groups_only_normalized_equivalent_names(tmp_path):
    data = tmp_path / "staging"
    data.mkdir()
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"teams": {"Manchester United": ["Man Utd"]}}', encoding="utf-8")
    fields = ["competition_id", "season", "source_id", "home_team", "away_team"]
    rows = [
        {"competition_id":"ENG1", "season":"2021-22", "source_id":"src",
         "home_team":"Manchester United FC", "away_team":"Arsenal FC"},
        {"competition_id":"UEFA_CL", "season":"2022-23", "source_id":"src",
         "home_team":"Manchester United FC", "away_team":"Arsenal FC"},
        {"competition_id":"ENG1", "season":"2023-24", "source_id":"src",
         "home_team":"Man Utd", "away_team":"Arsenal FC"},
    ]
    with (data / "sample.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report = scan_team_names(data, aliases)
    united = [r for r in report["registry"]
              if "Manchester United FC" in r["observed_names"]][0]
    assert united["name_occurrences"] == 2
    assert united["competitions"] == ["ENG1", "UEFA_CL"]
    assert report["normalization_policy"].startswith("Unicode NFKC")
    # Similar-looking or abbreviated names are not silently declared identical.
    assert united["explicitly_resolved"] is False
    man_utd = [r for r in report["registry"] if "Man Utd" in r["observed_names"]][0]
    assert man_utd["explicitly_resolved"] is True
    assert man_utd["canonical_name_candidate"] == "Manchester United"
    assert not any("Man Utd" in r["observed_names"] for r in report["unresolved_review_queue"])


def test_registry_rejects_empty_input(tmp_path):
    import pytest
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"teams": {}}', encoding="utf-8")
    with pytest.raises(ValueError, match="no staged CSV"):
        scan_team_names(tmp_path, aliases)


def test_registry_infers_missing_season_from_filename(tmp_path):
    data = tmp_path / "staging"
    data.mkdir()
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"teams": {}}', encoding="utf-8")
    fields = ["competition_id", "home_team", "away_team"]
    with (data / "eng1_2021-22.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({"competition_id": "ENG1", "home_team": "Arsenal", "away_team": "Chelsea"})
    report = scan_team_names(data, aliases)
    arsenal = next(r for r in report["registry"] if "Arsenal" in r["observed_names"])
    assert arsenal["seasons"] == ["2021-22"]

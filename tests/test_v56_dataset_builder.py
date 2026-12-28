import csv
import json

from scripts.build_training_dataset import build_dataset


def write_csv(path, rows):
    fields = ["match_id", "source_id", "competition_id", "league_code", "match_date",
              "home_team", "away_team", "home_goals", "away_goals", "status"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_builder_canonicalizes_aliases_and_excludes_extra_time(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    aliases = tmp_path / "aliases.json"
    aliases.write_text(json.dumps({"teams": {"Alpha FC": ["Alpha"], "Beta FC": ["Beta"],
                                               "Gamma FC": ["Gamma"], "Delta FC": ["Delta"]}}),
                       encoding="utf-8")
    rows = []
    fixtures = [
        ("2024-01-01", "Alpha", "Beta", 1, 0, "finished"),
        ("2024-01-02", "Beta FC", "Gamma", 0, 0, "finished"),
        ("2024-01-03", "Gamma FC", "Alpha FC", 2, 1, "finished"),
        ("2024-01-04", "Alpha FC", "Beta FC", 1, 1, "finished"),
        ("2024-01-05", "Beta FC", "Gamma FC", 1, 2, "finished"),
        ("2024-01-06", "Gamma FC", "Alpha FC", 3, 2, "finished"),
        ("2024-01-07", "Alpha FC", "Delta FC", 2, 0, "finished_extra_time"),
        ("2024-01-08", "Alpha FC", "Gamma FC", "", "", "scheduled"),
    ]
    for i, (day, home, away, hg, ag, status) in enumerate(fixtures):
        rows.append({"match_id": f"m{i}", "source_id": "test", "competition_id": "TEST",
                     "league_code": "TEST", "match_date": day, "home_team": home,
                     "away_team": away, "home_goals": hg, "away_goals": ag, "status": status})
    write_csv(data / "sample.csv", rows)
    features, report = build_dataset(data, aliases, min_prior_matches=1)
    assert report["status_counts"]["finished_extra_time"] == 1
    assert report["status_counts"]["scheduled"] == 1
    assert all(row["target_1x2"] in (0, 1, 2) for row in features)
    assert all("Delta FC" not in (row["home_team"], row["away_team"]) for row in features)
    assert report["identity_audit"]["passed"]
    assert sum(report["split_counts"].values()) == len(features)
    assert {row["split"] for row in features} == {"train", "validation", "test"}


def test_builder_fails_closed_on_duplicate_fixture(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"teams": {}}', encoding="utf-8")
    row = {"match_id": "a", "source_id": "s1", "competition_id": "TEST",
           "league_code": "TEST", "match_date": "2024-01-01", "home_team": "A",
           "away_team": "B", "home_goals": 1, "away_goals": 0, "status": "finished"}
    write_csv(data / "one.csv", [row, {**row, "match_id": "b", "source_id": "s2"}])
    import pytest
    with pytest.raises(ValueError, match="duplicate fixtures"):
        build_dataset(data, aliases, min_prior_matches=0)


def test_builder_enforces_source_and_file_level_training_permissions(tmp_path):
    data = tmp_path / "data" / "staging" / "europe"
    data.mkdir(parents=True)
    aliases = tmp_path / "data" / "team_aliases.json"
    aliases.write_text('{"teams": {}}', encoding="utf-8")

    allowed_rows = []
    fixtures = [
        ("2024-01-01", "A", "B", 1, 0),
        ("2024-01-02", "B", "C", 0, 0),
        ("2024-01-03", "C", "A", 2, 1),
        ("2024-01-04", "A", "B", 1, 1),
        ("2024-01-05", "B", "C", 1, 2),
        ("2024-01-06", "C", "A", 3, 2),
    ]
    for i, (day, home, away, hg, ag) in enumerate(fixtures):
        allowed_rows.append({
            "match_id": f"allowed-{i}", "source_id": "allowed_source",
            "competition_id": "TEST", "league_code": "TEST", "match_date": day,
            "home_team": home, "away_team": away, "home_goals": hg,
            "away_goals": ag, "status": "finished",
        })
    write_csv(data / "allowed.csv", allowed_rows)
    write_csv(data / "research_only.csv", [{
        **allowed_rows[0], "match_id": "research-only", "source_id": "restricted_source"
    }])

    registry = {
        "sources": [
            {"id": "allowed_source", "license": "CC0-1.0",
             "allowed_for_model_training": True,
             "staged_files": [{"path": "data/staging/europe/allowed.csv",
                               "training_eligible": True}]},
            {"id": "restricted_source", "license": "research only",
             "allowed_for_model_training": False,
             "staged_files": [{"path": "data/staging/europe/research_only.csv",
                               "training_eligible": False}]},
        ]
    }
    registry_path = tmp_path / "data" / "source_registry.json"
    registry_path.write_text(json.dumps(registry), encoding="utf-8")

    features, report = build_dataset(
        data, aliases, min_prior_matches=1,
        source_registry_path=registry_path, repository_root=tmp_path
    )
    assert report["source_registry_enforced"] is True
    assert [x["file"] for x in report["input_files"]] == [str(data / "allowed.csv")]
    assert "data/staging/europe/research_only.csv" in report["registry_excluded_files"]
    assert all(not row["match_id"].startswith("research") for row in features)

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
    ]
    for i, (day, home, away, hg, ag, status) in enumerate(fixtures):
        rows.append({"match_id": f"m{i}", "source_id": "test", "competition_id": "TEST",
                     "league_code": "TEST", "match_date": day, "home_team": home,
                     "away_team": away, "home_goals": hg, "away_goals": ag, "status": status})
    write_csv(data / "sample.csv", rows)
    features, report = build_dataset(data, aliases, min_prior_matches=1)
    assert report["status_counts"]["finished_extra_time"] == 1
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

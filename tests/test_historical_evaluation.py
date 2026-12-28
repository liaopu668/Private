from scripts.run_historical_league_evaluation import _eligible_entries


def test_only_source_and_file_cleared_entries_are_training_eligible():
    registry = {
        "sources": [
            {
                "id": "open_source",
                "allowed_for_model_training": True,
                "staged_files": [
                    {"path": "data/ok.csv", "training_eligible": True},
                    {"path": "data/review_only.csv", "training_eligible": False},
                ],
            },
            {
                "id": "restricted_source",
                "allowed_for_model_training": False,
                "staged_files": [
                    {"path": "data/restricted.csv", "training_eligible": True},
                ],
            },
        ]
    }
    entries = _eligible_entries(registry)
    assert entries == [
        ("open_source", {"path": "data/ok.csv", "training_eligible": True})
    ]

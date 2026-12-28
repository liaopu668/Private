import json

from scripts.audit_source_registry import audit_source_registry


def write_registry(tmp_path, sources):
    (tmp_path / "data").mkdir(exist_ok=True)
    registry = {"sources": sources}
    (tmp_path / "data" / "source_registry.json").write_text(
        json.dumps(registry), encoding="utf-8"
    )


def test_registry_audit_accepts_allowed_source_and_counts_rows(tmp_path):
    staged = tmp_path / "data" / "matches.csv"
    staged.parent.mkdir(exist_ok=True)
    staged.write_text("match_id,home_team\nm1,Alpha\nm2,Beta\n", encoding="utf-8")
    write_registry(tmp_path, [{
        "id": "cc0_source",
        "license": "CC0-1.0",
        "license_review_status": "recorded",
        "allowed_for_model_training": True,
        "staged_files": [{"path": "data/matches.csv", "training_eligible": True}],
    }])
    report = audit_source_registry("data/source_registry.json", tmp_path)
    assert report["passed"] is True
    assert report["summary"]["training_eligible_file_count"] == 1
    assert report["summary"]["row_counts"]["data/matches.csv"] == 2


def test_registry_audit_rejects_file_level_permission_escalation(tmp_path):
    staged = tmp_path / "data" / "research.csv"
    staged.parent.mkdir(exist_ok=True)
    staged.write_text("match_id\nm1\n", encoding="utf-8")
    write_registry(tmp_path, [{
        "id": "restricted_source",
        "license": "research only",
        "allowed_for_model_training": False,
        "staged_files": [{"path": "data/research.csv", "training_eligible": True}],
    }])
    report = audit_source_registry("data/source_registry.json", tmp_path)
    assert report["passed"] is False
    assert any("source is not" in item["issue"] for item in report["issues"])


def test_registry_audit_rejects_missing_staged_file(tmp_path):
    write_registry(tmp_path, [{
        "id": "source",
        "license": "CC0-1.0",
        "allowed_for_model_training": True,
        "staged_files": [{"path": "data/missing.csv", "training_eligible": True}],
    }])
    report = audit_source_registry("data/source_registry.json", tmp_path)
    assert report["passed"] is False
    assert any(item["issue"] == "staged file missing" for item in report["issues"])


def test_registry_audit_requires_review_status_for_training_enabled_source(tmp_path):
    write_registry(tmp_path, [{
        "id": "unreviewed_source",
        "license": "some licence",
        "allowed_for_model_training": True,
        "staged_files": [],
    }])
    # Enforce the repository policy in the fixture, as production does.
    registry_path = tmp_path / "data" / "source_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry["policy"] = {"require_license_review": True}
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    report = audit_source_registry("data/source_registry.json", tmp_path)
    assert report["passed"] is False
    assert any("licence review status" in item["issue"] for item in report["issues"])

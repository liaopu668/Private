"""Audit source-registry licence gates and staged file inventory.

This is a deterministic repository audit. It does not make legal conclusions;
it only enforces the permissions explicitly recorded in source_registry.json.
"""
import argparse
import csv
import json
from pathlib import Path


def audit_source_registry(registry_path, root="."):
    root = Path(root).resolve()
    registry_path = Path(registry_path)
    if not registry_path.is_absolute():
        registry_path = root / registry_path
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    sources = registry.get("sources")
    if not isinstance(sources, list):
        raise ValueError("source registry must contain a sources list")

    issues = []
    source_ids = set()
    seen_paths = set()
    summary = {
        "source_count": 0,
        "staged_file_count": 0,
        "training_eligible_file_count": 0,
        "research_only_file_count": 0,
        "row_counts": {},
    }

    for source in sources:
        source_id = str(source.get("id", "")).strip()
        if not source_id:
            issues.append({"source": None, "issue": "missing source id"})
            continue
        if source_id in source_ids:
            issues.append({"source": source_id, "issue": "duplicate source id"})
            continue
        source_ids.add(source_id)
        summary["source_count"] += 1

        source_training_allowed = source.get("allowed_for_model_training")
        if not isinstance(source_training_allowed, bool):
            issues.append({"source": source_id, "issue": "allowed_for_model_training must be boolean"})
            source_training_allowed = False
        if not str(source.get("license", "")).strip():
            issues.append({"source": source_id, "issue": "missing licence description"})
        if (registry.get("policy", {}).get("require_license_review") is True
                and source_training_allowed
                and not str(source.get("license_review_status", "")).strip()):
            issues.append({"source": source_id, "issue": "training-eligible source missing licence review status"})

        for item in source.get("staged_files", []):
            summary["staged_file_count"] += 1
            relative = str(item.get("path", "")).strip()
            eligible = item.get("training_eligible")
            if not relative:
                issues.append({"source": source_id, "issue": "staged file missing path"})
                continue
            if relative in seen_paths:
                issues.append({"source": source_id, "path": relative, "issue": "duplicate staged path"})
                continue
            seen_paths.add(relative)
            if not isinstance(eligible, bool):
                issues.append({"source": source_id, "path": relative, "issue": "training_eligible must be boolean"})
                eligible = False
            if eligible and not source_training_allowed:
                issues.append({"source": source_id, "path": relative,
                               "issue": "file is training-eligible but source is not"})
            if eligible and source_training_allowed:
                summary["training_eligible_file_count"] += 1
            else:
                summary["research_only_file_count"] += 1

            candidate = (root / relative).resolve()
            if root not in candidate.parents:
                issues.append({"source": source_id, "path": relative, "issue": "path escapes repository root"})
                continue
            if not candidate.is_file():
                issues.append({"source": source_id, "path": relative, "issue": "staged file missing"})
                continue
            if candidate.suffix.lower() == ".csv":
                try:
                    with candidate.open(newline="", encoding="utf-8-sig") as handle:
                        reader = csv.DictReader(handle)
                        if not reader.fieldnames:
                            raise ValueError("CSV header missing")
                        rows = sum(1 for _ in reader)
                    summary["row_counts"][relative] = rows
                    if rows == 0:
                        issues.append({"source": source_id, "path": relative, "issue": "CSV has no data rows"})
                except (OSError, UnicodeError, csv.Error, ValueError) as exc:
                    issues.append({"source": source_id, "path": relative,
                                   "issue": f"CSV unreadable: {exc}"})

    unknown = sorted(source_ids)
    for source in sources:
        for item in source.get("staged_files", []):
            if item.get("source_id") and item["source_id"] not in unknown:
                issues.append({"path": item.get("path"), "issue": "unknown staged source_id"})

    return {
        "passed": not issues,
        "summary": summary,
        "issues": issues,
        "policy_note": "This audit checks recorded permissions and file integrity only; it is not legal advice or an independent licence review.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default="data/source_registry.json")
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    report = audit_source_registry(args.registry, args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

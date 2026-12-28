"""Build one audited, chronological, alias-normalized historical 1X2 dataset."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from football_agi.match_identity import audit_match_identities
from football_agi.team_names import TeamNameResolver
from football_agi.training_dataset import build_1x2_training_rows
from football_agi.temporal_split import chronological_date_split

ALLOWED_STATUSES = {"finished", "finished_extra_time", "finished_penalties", "scheduled"}


def read_staged_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def load_training_eligible_paths(registry_path):
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    eligible = set()
    for source in registry.get("sources", []):
        source_allowed = source.get("allowed_for_model_training") is True
        for item in source.get("staged_files", []):
            if source_allowed and item.get("training_eligible") is True:
                eligible.add(str(item["path"]))
    return eligible


def collect_matches(input_dir, eligible_paths=None, repository_root="."):
    all_paths = sorted(Path(input_dir).glob("*.csv"))
    root = Path(repository_root).resolve()
    excluded = []
    paths = all_paths
    if eligible_paths is not None:
        paths = []
        for candidate in all_paths:
            try:
                relative = candidate.resolve().relative_to(root).as_posix()
            except ValueError:
                excluded.append(str(candidate))
                continue
            if relative in eligible_paths:
                paths.append(candidate)
            else:
                excluded.append(relative)
    if not paths:
        raise ValueError(f"no training-eligible staged CSV files found in {input_dir}")
    rows = []
    inventory = []
    for path in paths:
        if path.name.endswith("_template.csv"):
            continue
        batch = read_staged_csv(path)
        inventory.append({"file": str(path), "rows": len(batch)})
        for row in batch:
            row["source_file"] = path.name
            row["competition_id"] = row.get("competition_id") or row.get("league_code")
            row["match_date"] = str(row.get("match_date", ""))[:10]
            rows.append(row)
    return rows, inventory, excluded


def build_dataset(input_dir, aliases_path, min_prior_matches=3, source_registry_path=None, repository_root="."):
    eligible_paths = load_training_eligible_paths(source_registry_path) if source_registry_path else None
    raw, inventory, excluded_files = collect_matches(input_dir, eligible_paths, repository_root)
    resolver = TeamNameResolver.from_json(aliases_path)
    unresolved_names = sorted({
        name for row in raw for name in (row.get("home_team", ""), row.get("away_team", ""))
        if name and resolver.resolve(name) == name
    })
    canonical = []
    status_counts = Counter()
    for row in raw:
        status = str(row.get("status", "")).strip().lower()
        status_counts[status] += 1
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"unknown status {status!r} in {row.get('source_file')}")
        item = dict(row)
        item["home_team"] = resolver.resolve(row["home_team"])
        item["away_team"] = resolver.resolve(row["away_team"])
        item["league"] = item.get("competition_id") or item.get("league_code")
        canonical.append(item)

    identity_report = audit_match_identities(canonical)
    if identity_report["invalid_rows"]:
        raise ValueError(f"invalid match identities: {identity_report['invalid_rows'][:5]}")
    if identity_report["duplicate_fixture_count"]:
        raise ValueError(
            "duplicate fixtures detected; resolve source overlap before training: "
            f"{identity_report['duplicate_fixture_count']}"
        )

    # Only regulation-time finished matches can become standard 1X2 targets.
    regulation = [row for row in canonical if row["status"] == "finished"]
    feature_rows = build_1x2_training_rows(regulation, min_prior_matches=min_prior_matches)
    if len(feature_rows) < 3:
        raise ValueError("fewer than three feature rows; cannot create chronological splits")
    splits = chronological_date_split(feature_rows)
    split_by_id = {
        row["match_id"]: name
        for name in ("train", "validation", "test")
        for row in splits[name]
    }
    for row in feature_rows:
        row["split"] = split_by_id[row["match_id"]]
    report = {
        "input_files": inventory,
        "registry_excluded_files": excluded_files,
        "source_registry_enforced": source_registry_path is not None,
        "training_eligible_registry_path": str(source_registry_path) if source_registry_path else None,
        "raw_fixture_rows": len(raw),
        "status_counts": dict(sorted(status_counts.items())),
        "regulation_time_training_candidates": len(regulation),
        "feature_rows_after_minimum_history": len(feature_rows),
        "split_counts": {name: len(splits[name]) for name in ("train", "validation", "test")},
        "date_boundaries": splits["date_boundaries"],
        "identity_audit": identity_report,
        "unresolved_team_name_count": len(unresolved_names),
        "unresolved_team_names": unresolved_names,
        "alias_policy": "explicit aliases only; unresolved names are preserved, never fuzzy-merged",
        "temporal_policy": "all same-calendar-day results are applied only after that date's features are generated",
        "target_policy": "finished regulation-time 1X2 only; extra-time and penalty decisions excluded",
        "kickoff_policy": "date-only records do not receive fabricated UTC timestamps",
    }
    return feature_rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default="data/staging/europe")
    parser.add_argument("--aliases", default="data/team_aliases.json")
    parser.add_argument("--min-prior-matches", type=int, default=3)
    parser.add_argument("--source-registry", default="data/source_registry.json",
                        help="source registry; only files cleared at both source and file level are eligible")
    parser.add_argument("--out", default="data/processed/europe_1x2_features.csv")
    parser.add_argument("--report", default="data/processed/europe_1x2_build_report.json")
    args = parser.parse_args()
    rows, report = build_dataset(args.input_dir, args.aliases, args.min_prior_matches,
                                 source_registry_path=args.source_registry)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report["output_csv"] = str(output)
    report["output_rows"] = len(rows)
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

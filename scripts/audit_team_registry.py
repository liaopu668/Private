"""Audit staged team names and emit a reviewable identity registry."""
import argparse
import csv
import json
import re
from collections import defaultdict, Counter
from pathlib import Path

from football_agi.team_names import TeamNameResolver, normalize_team_name


def _season_from_filename(filename):
    """Infer a season label only from an explicit season token in the source filename."""
    match = re.search(r"(?<!\\d)((?:19|20)\\d{2}-(?:\\d{2}|\\d{4})|(?:19|20)\\d{2})(?!\\d)", filename)
    return match.group(1) if match else ""


def scan_team_names(input_dir, aliases_path):
    resolver = TeamNameResolver.from_json(aliases_path)
    groups = defaultdict(lambda: {
        "normalized_key": "", "observed_names": Counter(),
        "competitions": set(), "seasons": set(), "sources": set()
    })
    files = sorted(Path(input_dir).glob("*.csv"))
    if not files:
        raise ValueError(f"no staged CSV files found in {input_dir}")
    total_rows = 0
    for path in files:
        if path.name.endswith("_template.csv"):
            continue
        filename_season = _season_from_filename(path.stem)
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                total_rows += 1
                for side in ("home", "away"):
                    name = (row.get(f"{side}_team") or "").strip()
                    if not name:
                        continue
                    key = normalize_team_name(name)
                    group = groups[key]
                    group["normalized_key"] = key
                    group["observed_names"][name] += 1
                    group["competitions"].add(row.get("competition_id") or row.get("league_code") or "")
                    group["seasons"].add(row.get("season") or filename_season)
                    group["sources"].add(row.get("source_id") or "")
    registry, unresolved = [], []
    for key, group in sorted(groups.items()):
        names = sorted(group["observed_names"])
        resolved_names = sorted({resolver.resolve(name) for name in names})
        record = {
            "normalized_key": key,
            "canonical_name_candidate": resolved_names[0] if len(resolved_names) == 1 else names[0],
            "observed_names": names,
            "name_occurrences": sum(group["observed_names"].values()),
            "name_frequencies": dict(sorted(group["observed_names"].items())),
            "competitions": sorted(x for x in group["competitions"] if x),
            "seasons": sorted(x for x in group["seasons"] if x),
            "sources": sorted(x for x in group["sources"] if x),
            "identity_note": ("explicit alias mapping exists for every observed name" if all(
                resolver.resolve(name) != name or normalize_team_name(name) in resolver.aliases
                for name in names
            ) else "one or more observed names require manual identity review"),
            "explicitly_resolved": all(resolver.resolve(name) != name or
                                       normalize_team_name(name) in resolver.aliases
                                       for name in names)
        }
        registry.append(record)
        if not record["explicitly_resolved"]:
            unresolved.append(record)
    return {
        "input_files": [str(p) for p in files if not p.name.endswith("_template.csv")],
        "total_fixture_rows_scanned": total_rows,
        "unique_normalized_name_groups": len(registry),
        "unresolved_normalized_groups": len(unresolved),
        "normalization_policy": "Unicode NFKC/NFKD, casefold, diacritic and punctuation normalization only",
        "identity_policy": "No fuzzy matching; normalized-name groups are candidates, not proof of legal club identity",
        "registry": registry,
        "unresolved_review_queue": unresolved,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default="data/staging/europe")
    parser.add_argument("--aliases", default="data/team_aliases.json")
    parser.add_argument("--out", default="data/processed/team_identity_audit.json")
    args = parser.parse_args()
    report = scan_team_names(args.input_dir, args.aliases)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("registry", "unresolved_review_queue")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

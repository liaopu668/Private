"""Batch fetch configured OpenFootball league/season JSON files."""
import argparse
import csv
import json
from pathlib import Path
from football_agi.openfootball_batch import import_competitions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", default="data/competition_catalog.json")
    parser.add_argument("--seasons", nargs="+", required=True, help="e.g. 2024-25 2025-26")
    parser.add_argument("--competitions", nargs="*", help="catalog IDs; default: all catalog entries")
    parser.add_argument("--out", required=True, help="normalized matches CSV")
    parser.add_argument("--report", required=True, help="JSON import audit report")
    args = parser.parse_args()
    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    rows, report = import_competitions(catalog, args.seasons, args.competitions)
    if rows:
        fields = list(rows[0])
        with open(args.out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("total_rows", "files_attempted", "files_imported", "files_failed")},
                     ensure_ascii=False))
    if report["files_failed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

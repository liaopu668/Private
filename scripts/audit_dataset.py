"""Run basic integrity checks against normalized CSV files."""
import argparse
import csv
import json
from football_agi.data_quality import audit_match_rows, audit_odds_rows


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--matches", help="normalized matches CSV")
    parser.add_argument("--odds", help="normalized odds CSV")
    args = parser.parse_args()
    report = {}
    if args.matches:
        report["matches"] = audit_match_rows(read_csv(args.matches))
    if args.odds:
        report["odds"] = audit_odds_rows(read_csv(args.odds))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(not section["passed"] for section in report.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

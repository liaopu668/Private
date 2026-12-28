"""Run integrity, coverage and team-identity audits on normalized CSV files."""
import argparse
import csv
import json
from football_agi.data_quality import (audit_match_rows, audit_odds_rows,
                                       summarize_match_coverage)
from football_agi.team_names import TeamNameResolver


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--matches", help="normalized matches CSV")
    parser.add_argument("--odds", help="normalized odds CSV")
    parser.add_argument("--aliases", help="optional team_aliases.json for identity audit")
    args = parser.parse_args()
    report = {}
    failed = False
    if args.matches:
        rows = read_csv(args.matches)
        match_audit = audit_match_rows(rows)
        report["matches"] = match_audit
        report["coverage"] = summarize_match_coverage(rows)
        failed = failed or not match_audit["passed"]
        if args.aliases:
            resolver = TeamNameResolver.from_json(args.aliases)
            names = sorted({name.strip() for row in rows
                            for name in (row.get("home_team", ""), row.get("away_team", ""))
                            if name and name.strip()})
            report["team_identity"] = resolver.audit_names(names)
    if args.odds:
        odds_audit = audit_odds_rows(read_csv(args.odds))
        report["odds"] = odds_audit
        failed = failed or not odds_audit["passed"]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

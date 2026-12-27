"""Build/update the local SQLite store from normalized CSV files."""
import argparse
import csv
import json
from football_agi.odds_store import initialize_store, import_matches, import_odds_rows, store_counts


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--matches", required=True)
    parser.add_argument("--odds")
    parser.add_argument("--odds-source-id", default="")
    parser.add_argument("--confirm-odds-license-cleared", action="store_true",
                        help="assert that written permission/licence covers this intended ingestion and model use")
    args = parser.parse_args()
    initialize_store(args.db)
    match_rows = read_csv(args.matches)
    inserted_matches = import_matches(args.db, match_rows)
    result = {"matches_inserted": inserted_matches}
    if args.odds:
        if not args.odds_source_id:
            parser.error("--odds-source-id is required with --odds")
        result["odds"] = import_odds_rows(
            args.db, read_csv(args.odds), args.odds_source_id,
            license_cleared=args.confirm_odds_license_cleared)
    result["totals"] = store_counts(args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

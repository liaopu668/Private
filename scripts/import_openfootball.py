"""Fetch one OpenFootball season JSON and export normalized match CSV."""
import argparse
import csv
from football_agi.openfootball_ingest import fetch_openfootball_season, parse_openfootball_payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="official raw.githubusercontent.com/openfootball URL")
    parser.add_argument("--league", required=True, help="league code, e.g. en.1")
    parser.add_argument("--season", required=True, help="season label, e.g. 2025-26")
    parser.add_argument("--out", required=True, help="output CSV path")
    args = parser.parse_args()
    payload = fetch_openfootball_season(args.url)
    rows = parse_openfootball_payload(payload, args.league, args.season)
    if not rows:
        raise SystemExit("No matches found; check league and season URL")
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()

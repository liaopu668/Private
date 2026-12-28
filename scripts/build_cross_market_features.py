"""Build synchronized 1X2, Asian handicap and totals features from normalized odds."""
import argparse
import csv
import json
from pathlib import Path

from football_agi.cross_market import build_cross_market_features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odds", required=True, help="normalized odds CSV")
    parser.add_argument("--matches", required=True, help="internal matches CSV with match_id,kickoff_utc")
    parser.add_argument("--max-skew-seconds", type=int, default=300)
    parser.add_argument("--out", default="artifacts/cross_market_features.json")
    args = parser.parse_args()
    with open(args.odds, newline="", encoding="utf-8-sig") as handle:
        odds = list(csv.DictReader(handle))
    with open(args.matches, newline="", encoding="utf-8-sig") as handle:
        matches = list(csv.DictReader(handle))
    kickoff = {row["match_id"]: row.get("kickoff_utc", "") for row in matches}
    report = build_cross_market_features(odds, kickoff, args.max_skew_seconds)
    report["input"] = {"odds_rows": len(odds), "internal_matches": len(matches)}
    report["policy"] = (
        "strict pre-kickoff only; exact match and bookmaker; no cross-book imputation; "
        "nearest market snapshots within configured time skew"
    )
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output), "features": len(report["features"]),
        "exclusions": len(report["exclusions"]), "issues": len(report["issues"]),
        "max_skew_seconds": args.max_skew_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

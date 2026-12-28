"""Build auditable bookmaker market timelines from normalized odds and match CSVs."""
import argparse
import csv
import json
from pathlib import Path

from football_agi.odds_timeline import build_market_timelines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odds", required=True, help="normalized odds CSV from provider collector")
    parser.add_argument("--matches", required=True, help="internal normalized match CSV with kickoff_utc")
    parser.add_argument("--near-kickoff-minutes", type=int, default=60)
    parser.add_argument("--out", default="data/odds_snapshots/market_timelines.json")
    args = parser.parse_args()
    with open(args.odds, newline="", encoding="utf-8-sig") as handle:
        odds = list(csv.DictReader(handle))
    with open(args.matches, newline="", encoding="utf-8-sig") as handle:
        matches = list(csv.DictReader(handle))
    kickoff = {row["match_id"]: row.get("kickoff_utc", "") for row in matches}
    report = build_market_timelines(odds, kickoff, args.near_kickoff_minutes)
    report["input"] = {"odds_rows": len(odds), "internal_matches": len(matches)}
    report["policy"] = "derived observation proxies only; no official opening/closing labels inferred"
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "market_timelines": len(report["timelines"]),
        "issues": len(report["issues"]),
        "phase_policy": report["policy"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Analyze selected bookmaker snapshots from normalized one-row-per-selection odds CSV."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from football_agi.market_analysis import (
    compare_market_snapshots, cross_bookmaker_consensus, snapshot_market_metrics,
)


def _snapshot_rows(rows):
    grouped = defaultdict(list)
    for row in rows:
        key = (row["match_id"], row["bookmaker"], row["market"],
               row["phase"], row["captured_at_utc"])
        grouped[key].append(row)
    snapshots = []
    for key, group in grouped.items():
        labels, odds = [], []
        for row in sorted(group, key=lambda x: x["selection"]):
            labels.append(row["selection"])
            odds.append(float(row["decimal_odds"]))
        snapshots.append({
            "match_id": key[0], "bookmaker": key[1], "market": key[2],
            "phase": key[3], "captured_at_utc": key[4],
            "selections": labels, "odds": odds,
        })
    return snapshots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odds", required=True)
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--market", choices=["1x2", "asian_handicap", "totals"], default="1x2")
    parser.add_argument("--out", default="artifacts/market_analysis.json")
    args = parser.parse_args()
    with open(args.odds, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    rows = [r for r in rows if r["match_id"] == args.match_id
            and r["market"].lower() == args.market]
    snapshots = _snapshot_rows(rows)
    by_book = defaultdict(list)
    for item in snapshots:
        by_book[item["bookmaker"]].append(item)
    metrics, movements = [], []
    for bookmaker, series in sorted(by_book.items()):
        series.sort(key=lambda x: x["captured_at_utc"])
        metrics.extend(snapshot_market_metrics(x) for x in series)
        if len(series) >= 2 and set(series[0]["selections"]) == set(series[-1]["selections"]):
            movements.append(compare_market_snapshots(series[0], series[-1]))
    # Consensus is calculated only within an exact common timestamp + selection cohort.
    cohorts = defaultdict(list)
    for item in snapshots:
        cohorts[(item["captured_at_utc"], tuple(sorted(item["selections"])))].append(item)
    consensus = []
    for (_, _), cohort in sorted(cohorts.items()):
        if len(cohort) >= 2:
            try:
                consensus.append(cross_bookmaker_consensus(cohort))
            except ValueError:
                continue
    report = {
        "match_id": args.match_id, "market": args.market,
        "snapshot_count": len(snapshots), "snapshot_metrics": metrics,
        "first_to_last_observed_movement": movements,
        "cross_bookmaker_consensus": consensus,
        "de_vig_method": "proportional",
        "limitations": [
            "This report is descriptive and does not issue picks or staking advice.",
            "Handicap/total lines are encoded in selection labels and only identical lines are compared.",
            "No automatic sharp-book ranking, causal inference or edge claim is made.",
            "Observed snapshots are not relabelled as official opening/live/closing prices.",
        ],
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "snapshots": len(snapshots),
                      "movement_pairs": len(movements), "consensus_cohorts": len(consensus)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

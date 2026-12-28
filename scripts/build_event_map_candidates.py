"""Build human-reviewable provider event -> internal match mapping candidates."""
import argparse
import csv
import json
from pathlib import Path

from football_agi.odds_collection import build_event_map_candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True, help="JSON array from provider /events or odds response")
    parser.add_argument("--matches", required=True, help="normalized internal match CSV")
    parser.add_argument("--aliases", default="data/team_aliases.json")
    parser.add_argument("--tolerance-hours", type=float, default=6)
    parser.add_argument("--out", default="data/the_odds_api_event_map_candidates.json")
    args = parser.parse_args()
    events = json.loads(Path(args.events).read_text(encoding="utf-8"))
    with open(args.matches, newline="", encoding="utf-8-sig") as handle:
        matches = list(csv.DictReader(handle))
    aliases = json.loads(Path(args.aliases).read_text(encoding="utf-8")).get("teams", {})
    candidates = build_event_map_candidates(events, matches, aliases, args.tolerance_hours)
    report = {
        "policy": "candidate generation only; no automatic event linking",
        "tolerance_hours": args.tolerance_hours,
        "events": candidates,
        "review_required_count": sum(x["status"] == "review_required" for x in candidates),
        "ambiguous_count": sum(x["status"] == "ambiguous" for x in candidates),
        "unresolved_count": sum(x["status"] == "unresolved" for x in candidates),
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

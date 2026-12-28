"""Summarize team participation by competition and season without inferring promotions."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from football_agi.team_names import TeamNameResolver, normalize_team_name


def season_from_filename(filename):
    match = re.search(r"(?<!\\d)((?:19|20)\\d{2}-(?:\\d{2}|\\d{4})|(?:19|20)\\d{2})(?!\\d)", filename)
    return match.group(1) if match else ""


def audit_team_seasons(input_dir, aliases_path):
    resolver = TeamNameResolver.from_json(aliases_path)
    paths = sorted(p for p in Path(input_dir).glob("*.csv") if not p.name.endswith("_template.csv"))
    if not paths:
        raise ValueError(f"no staged CSV files found in {input_dir}")
    groups = defaultdict(lambda: {
        "observed_names": Counter(), "appearances": 0, "home_appearances": 0,
        "away_appearances": 0, "status_counts": Counter(), "dates": [],
        "source_files": set()
    })
    competition_seasons = set()
    for path in paths:
        filename_season = season_from_filename(path.stem)
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                competition = (row.get("competition_id") or row.get("league_code") or "").strip()
                season = (row.get("season") or filename_season).strip()
                if not competition or not season:
                    continue
                competition_seasons.add((competition, season))
                status = (row.get("status") or "unknown").strip().lower()
                match_date = (row.get("match_date") or "")[:10]
                for side in ("home", "away"):
                    observed = (row.get(f"{side}_team") or "").strip()
                    if not observed:
                        continue
                    canonical = resolver.resolve(observed)
                    key = (competition, season, normalize_team_name(canonical))
                    item = groups[key]
                    item["observed_names"][observed] += 1
                    item["appearances"] += 1
                    item[f"{side}_appearances"] += 1
                    item["status_counts"][status] += 1
                    if match_date:
                        item["dates"].append(match_date)
                    item["source_files"].add(path.name)

    records = []
    for (competition, season, team_key), item in sorted(groups.items()):
        records.append({
            "competition_id": competition,
            "season": season,
            "team_key": team_key,
            "canonical_name": sorted({resolver.resolve(n) for n in item["observed_names"]})[0],
            "observed_names": sorted(item["observed_names"]),
            "name_frequencies": dict(sorted(item["observed_names"].items())),
            "appearances": item["appearances"],
            "home_appearances": item["home_appearances"],
            "away_appearances": item["away_appearances"],
            "status_counts": dict(sorted(item["status_counts"].items())),
            "first_match_date": min(item["dates"]) if item["dates"] else None,
            "last_match_date": max(item["dates"]) if item["dates"] else None,
            "source_files": sorted(item["source_files"]),
        })

    by_team = defaultdict(list)
    for record in records:
        by_team[record["team_key"]].append(record)
    transitions = []
    for team_key, entries in sorted(by_team.items()):
        entries.sort(key=lambda x: (x["season"], x["competition_id"]))
        competitions = sorted({x["competition_id"] for x in entries})
        if len(competitions) > 1:
            transitions.append({
                "team_key": team_key,
                "canonical_name": entries[0]["canonical_name"],
                "competition_seasons": [
                    {"competition_id": x["competition_id"], "season": x["season"]}
                    for x in entries
                ],
                "review_required": True,
                "note": "competition changes are candidates for manual review, not proof of promotion, relegation or club continuity"
            })
    return {
        "input_files": [p.name for p in paths],
        "competition_season_count": len(competition_seasons),
        "team_competition_season_records": len(records),
        "team_records": records,
        "competition_transition_review_queue": transitions,
        "identity_policy": "explicit aliases plus deterministic Unicode normalization only; no fuzzy merging",
        "promotion_policy": "no promotion or relegation is inferred from competition changes alone"
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default="data/staging/europe")
    parser.add_argument("--aliases", default="data/team_aliases.json")
    parser.add_argument("--out", default="data/processed/team_season_audit.json")
    args = parser.parse_args()
    report = audit_team_seasons(args.input_dir, args.aliases)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("team_records", "competition_transition_review_queue")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

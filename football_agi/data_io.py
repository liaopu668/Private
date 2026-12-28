"""CSV ingestion with explicit timestamp and pre-kickoff safeguards."""
import csv
from datetime import datetime, timezone


def parse_utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include timezone information")
    return parsed.astimezone(timezone.utc)


def load_matches_csv(path):
    required = {"match_id", "league", "kickoff_utc", "home_team", "away_team", "home_goals", "away_goals"}
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"missing match columns: {sorted(missing)}")
        for row in reader:
            rows.append({
                "match_id": row["match_id"],
                "league": row["league"],
                "kickoff_utc": parse_utc(row["kickoff_utc"]),
                "home_team": row["home_team"],
                "away_team": row["away_team"],
                "home_goals": int(row["home_goals"]),
                "away_goals": int(row["away_goals"]),
            })
    return rows


def load_normalized_matches_csv(path):
    """Load OpenFootball normalized rows without fabricating kickoff timestamps.

    Date-only records keep kickoff_utc=None and retain their source match_date.
    """
    required = {"match_id", "league_code", "match_date", "home_team", "away_team",
                "home_goals", "away_goals", "status"}
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"missing normalized match columns: {sorted(missing)}")
        for row in reader:
            if not row or not any(str(value or "").strip() for value in row.values()):
                continue
            match_date = str(row["match_date"]).strip()
            datetime.fromisoformat(match_date).date()
            status = str(row["status"]).strip().lower()
            finished = status == "finished"
            rows.append({
                "match_id": row["match_id"],
                "league": row["league_code"],
                "match_date": match_date,
                "kickoff_utc": parse_utc(row["kickoff_utc"]) if row.get("kickoff_utc", "").strip() else None,
                "home_team": row["home_team"],
                "away_team": row["away_team"],
                "home_goals": int(row["home_goals"]) if finished else None,
                "away_goals": int(row["away_goals"]) if finished else None,
                "status": status,
                "kickoff_time_known": bool(row.get("kickoff_time_known", "").lower() == "true"),
            })
    return rows


def load_odds_csv(path):
    required = {"match_id", "captured_at_utc", "bookmaker", "market", "phase", "selection", "decimal_odds"}
    grouped = {}
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"missing odds columns: {sorted(missing)}")
        for row in reader:
            key = (row["match_id"], row["captured_at_utc"], row["bookmaker"], row["market"], row["phase"])
            grouped.setdefault(key, []).append((row["selection"], float(row["decimal_odds"])))
    return [{
        "match_id": k[0], "captured_at_utc": parse_utc(k[1]),
        "bookmaker": k[2], "market": k[3], "phase": k[4],
        "selections": [x[0] for x in v], "odds": [x[1] for x in v],
    } for k, v in grouped.items()]


def latest_pre_kickoff_snapshot(snapshots, kickoff_utc, market=None):
    eligible = [s for s in snapshots
                if s["captured_at_utc"] < kickoff_utc
                and (market is None or s["market"] == market)]
    return max(eligible, key=lambda s: s["captured_at_utc"]) if eligible else None

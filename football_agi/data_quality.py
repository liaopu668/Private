"""Data quality checks for match and odds datasets."""
from collections import defaultdict
from datetime import datetime

def _parse_aware_timestamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone required")
    return parsed

def audit_match_rows(rows):
    issues, seen = [], set()
    for i, row in enumerate(rows):
        key = row.get("match_id")
        if not key: issues.append({"row": i, "code": "missing_match_id"})
        elif key in seen: issues.append({"row": i, "code": "duplicate_match_id", "match_id": key})
        seen.add(key)
        if not row.get("home_team") or not row.get("away_team"):
            issues.append({"row": i, "code": "missing_team"})
        if row.get("home_team") == row.get("away_team"):
            issues.append({"row": i, "code": "same_home_away_team"})
        hg, ag, status = row.get("home_goals"), row.get("away_goals"), row.get("status")
        if status == "finished":
            try:
                if int(hg) < 0 or int(ag) < 0: raise ValueError
            except (TypeError, ValueError):
                issues.append({"row": i, "code": "invalid_final_score"})
        elif hg not in ("", None) or ag not in ("", None):
            issues.append({"row": i, "code": "score_present_for_unfinished_match"})
    return {"rows": len(rows), "issues": issues, "passed": not issues}

def audit_odds_rows(rows):
    issues, grouped = [], defaultdict(list)
    for i, row in enumerate(rows):
        try:
            if float(row["decimal_odds"]) <= 1: raise ValueError
        except (KeyError, TypeError, ValueError):
            issues.append({"row": i, "code": "invalid_decimal_odds"})
        captured = None
        try: captured = _parse_aware_timestamp(row.get("captured_at_utc", ""))
        except (TypeError, ValueError):
            issues.append({"row": i, "code": "invalid_or_timezone_missing_capture_timestamp"})
        kickoff_value = row.get("kickoff_utc")
        if kickoff_value and captured is not None:
            try:
                if captured >= _parse_aware_timestamp(kickoff_value):
                    issues.append({"row": i, "code": "odds_not_strictly_pre_kickoff"})
            except (TypeError, ValueError):
                issues.append({"row": i, "code": "invalid_or_timezone_missing_kickoff_timestamp"})
        if not row.get("selection"):
            issues.append({"row": i, "code": "missing_selection"})
        key = (row.get("match_id"), row.get("market"), row.get("captured_at_utc"), row.get("bookmaker"))
        grouped[key].append(row.get("selection"))
    for key, selections in grouped.items():
        if len(selections) != len(set(selections)):
            issues.append({"group": key, "code": "duplicate_market_selection"})
    return {"rows": len(rows), "issues": issues, "passed": not issues}

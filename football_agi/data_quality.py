"""Data quality checks for match and odds datasets."""
from collections import Counter


def audit_match_rows(rows):
    issues = []
    seen = set()
    for i, row in enumerate(rows):
        key = row.get("match_id")
        if not key:
            issues.append({"row": i, "code": "missing_match_id"})
        elif key in seen:
            issues.append({"row": i, "code": "duplicate_match_id", "match_id": key})
        seen.add(key)
        if not row.get("home_team") or not row.get("away_team"):
            issues.append({"row": i, "code": "missing_team"})
        if row.get("home_team") == row.get("away_team"):
            issues.append({"row": i, "code": "same_home_away_team"})
        status = row.get("status")
        hg, ag = row.get("home_goals"), row.get("away_goals")
        if status == "finished":
            try:
                if int(hg) < 0 or int(ag) < 0:
                    raise ValueError
            except (TypeError, ValueError):
                issues.append({"row": i, "code": "invalid_final_score"})
        elif hg not in ("", None) or ag not in ("", None):
            issues.append({"row": i, "code": "score_present_for_unfinished_match"})
    return {"rows": len(rows), "issues": issues, "passed": not issues}


def audit_odds_rows(rows):
    issues = []
    grouped = {}
    for i, row in enumerate(rows):
        try:
            price = float(row["decimal_odds"])
            if price <= 1:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            issues.append({"row": i, "code": "invalid_decimal_odds"})
        if not row.get("captured_at_utc"):
            issues.append({"row": i, "code": "missing_capture_timestamp"})
        key = (row.get("match_id"), row.get("market"), row.get("captured_at_utc"), row.get("bookmaker"))
        grouped.setdefault(key, []).append(row.get("selection"))
    for key, selections in grouped.items():
        if len(selections) != len(set(selections)):
            issues.append({"group": key, "code": "duplicate_market_selection"})
    return {"rows": len(rows), "issues": issues, "passed": not issues}

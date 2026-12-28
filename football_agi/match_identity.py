"""Stable cross-source fixture identity using explicit aliases only."""
import hashlib
import json
from datetime import date
from .team_names import normalize_team_name

def build_match_identity(row, resolver=None):
    league = str(row.get("competition_id") or row.get("league_code") or row.get("league") or "").strip().casefold()
    if not league:
        raise ValueError("league/competition identifier is required")
    match_date = date.fromisoformat(str(row.get("match_date", ""))).isoformat()
    def canonical(name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("team name must be a non-empty string")
        resolved = resolver.resolve(name) if resolver else name.strip()
        key = normalize_team_name(resolved)
        if not key:
            raise ValueError("team name has no normalizable letters or digits")
        return resolved, key
    home, home_key = canonical(row.get("home_team"))
    away, away_key = canonical(row.get("away_team"))
    if home_key == away_key:
        raise ValueError("home and away resolve to the same team")
    payload = json.dumps([league, match_date, home_key, away_key], ensure_ascii=False, separators=(",", ":"))
    return {"match_key": "fx_" + hashlib.sha256(payload.encode("utf-8")).hexdigest(),
            "canonical_home_team": home, "canonical_away_team": away}

def enrich_match_identity(row, resolver=None):
    enriched = dict(row)
    enriched.setdefault("source_match_id", row.get("match_id", ""))
    enriched.update(build_match_identity(row, resolver))
    return enriched

def audit_match_identities(rows, resolver=None):
    grouped, invalid_rows = {}, []
    for index, row in enumerate(rows):
        try:
            identity = build_match_identity(row, resolver)
        except (TypeError, ValueError) as exc:
            invalid_rows.append({"row": index, "error": str(exc)})
            continue
        grouped.setdefault(identity["match_key"], []).append({
            "row": index, "source_id": row.get("source_id", ""),
            "source_match_id": row.get("source_match_id", row.get("match_id", "")),
            "league": row.get("competition_id") or row.get("league_code") or row.get("league"),
            "match_date": row.get("match_date"), "home_team": row.get("home_team"),
            "away_team": row.get("away_team")})
    duplicates = [{"match_key": key, "records": records}
                  for key, records in sorted(grouped.items()) if len(records) > 1]
    return {"rows": len(rows), "unique_match_keys": len(grouped),
            "duplicate_fixture_groups": duplicates,
            "duplicate_fixture_count": sum(len(x["records"]) - 1 for x in duplicates),
            "invalid_rows": invalid_rows,
            "passed": not duplicates and not invalid_rows}

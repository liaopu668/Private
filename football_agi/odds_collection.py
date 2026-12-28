"""Deterministic provider discovery, event-link candidates and snapshot deduplication.

No candidate is auto-approved. Provider event IDs must be manually reviewed before
being copied into the production event map.
"""
from datetime import datetime, timezone

from football_agi.team_names import TeamNameResolver


def _utc(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


def build_soccer_sport_catalogue(sports, retrieved_at_utc):
    """Keep active soccer sport keys from /v4/sports; do not infer league identity."""
    retrieved = _utc(retrieved_at_utc).isoformat().replace("+00:00", "Z")
    catalogue = []
    for item in sports:
        key = str(item.get("key", "")).strip()
        if not key.startswith("soccer_"):
            continue
        catalogue.append({
            "sport_key": key,
            "group": item.get("group"),
            "title": item.get("title"),
            "description": item.get("description"),
            "active": bool(item.get("active", False)),
            "has_outrights": bool(item.get("has_outrights", False)),
            "retrieved_at_utc": retrieved,
            "identity_policy": "provider sport key retained; competition identity not inferred from title",
        })
    return sorted(catalogue, key=lambda x: x["sport_key"])


def build_event_map_candidates(provider_events, matches, aliases=None, tolerance_hours=6):
    """Generate exact-team/time-window candidates. Every output requires manual review."""
    if tolerance_hours <= 0:
        raise ValueError("tolerance_hours must be positive")
    resolver = TeamNameResolver(aliases or {})
    output = []
    for event in provider_events:
        event_id = str(event.get("id", "")).strip()
        if not event_id:
            continue
        try:
            provider_time = _utc(event["commence_time"])
        except (KeyError, TypeError, ValueError):
            output.append({"provider_event_id": event_id, "status": "unresolved",
                           "reason": "missing_or_invalid_timezone_aware_kickoff", "candidates": []})
            continue
        p_home = resolver.resolve(str(event.get("home_team", "")).strip())
        p_away = resolver.resolve(str(event.get("away_team", "")).strip())
        candidates = []
        for match in matches:
            if not match.get("kickoff_utc"):
                continue
            try:
                match_time = _utc(match["kickoff_utc"])
            except (TypeError, ValueError):
                continue
            if resolver.resolve(str(match.get("home_team", "")).strip()) != p_home:
                continue
            if resolver.resolve(str(match.get("away_team", "")).strip()) != p_away:
                continue
            delta = abs((provider_time - match_time).total_seconds()) / 3600
            if delta <= tolerance_hours:
                candidates.append({
                    "match_id": match["match_id"],
                    "league": match.get("league", match.get("league_code")),
                    "kickoff_delta_hours": round(delta, 4),
                    "reason": "exact_resolved_home_away_and_kickoff_within_tolerance",
                })
        candidates.sort(key=lambda x: (x["kickoff_delta_hours"], x["match_id"]))
        status = "review_required" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved"
        reason = ("single_candidate_still_requires_human_confirmation" if len(candidates) == 1
                  else "multiple_internal_fixtures_match" if candidates
                  else "no_exact_team_and_time_candidate")
        output.append({
            "provider_event_id": event_id,
            "sport_key": event.get("sport_key"),
            "provider_home_team": event.get("home_team"),
            "provider_away_team": event.get("away_team"),
            "provider_commence_time": provider_time.isoformat().replace("+00:00", "Z"),
            "status": status,
            "reason": reason,
            "candidates": candidates,
        })
    return output


def deduplicate_observation_rows(rows):
    """Drop exact repeated observations; quarantine same-key conflicting prices.

    Distinct capture timestamps are retained even when prices are unchanged.
    """
    grouped = {}
    for row in rows:
        captured = _utc(row["captured_at_utc"]).isoformat().replace("+00:00", "Z")
        key = (str(row["match_id"]), str(row["source_id"]), str(row["bookmaker"]),
               str(row["market"]), str(row["phase"]), str(row["selection"]), captured)
        grouped.setdefault(key, []).append(row)
    accepted, duplicates, conflicts = [], 0, []
    for key, group in grouped.items():
        prices = {float(item["decimal_odds"]) for item in group}
        if len(prices) > 1:
            conflicts.append({
                "key": list(key),
                "prices": sorted(prices),
                "rows": len(group),
                "code": "same_timestamp_conflicting_prices",
            })
            continue
        accepted.append(group[0])
        duplicates += len(group) - 1
    accepted.sort(key=lambda r: (r["match_id"], r["captured_at_utc"], r["bookmaker"],
                                 r["market"], r["selection"]))
    return {"rows": accepted, "duplicates_dropped": duplicates, "conflicts": conflicts}

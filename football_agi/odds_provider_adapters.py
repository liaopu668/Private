"""Provider adapters for timestamped The Odds API v4 JSON snapshots.

The adapter never invents bookmaker opening/closing labels. Live API observations
are labelled 'observed'; provider market last_update is retained as capture time.
"""
from datetime import datetime, timezone


def _aware_utc(value, field):
    if not value:
        raise ValueError(f"missing {field}")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _decimal_price(value):
    price = float(value)
    if price <= 1.0:
        raise ValueError("The Odds API response must use decimal odds > 1.0")
    return price


def _market_selection(market_key, outcome, home_team, away_team):
    name = str(outcome.get("name", "")).strip()
    point = outcome.get("point")
    if market_key == "h2h":
        if name == home_team:
            return "H"
        if name == away_team:
            return "A"
        if name.casefold() in {"draw", "tie"}:
            return "D"
        raise ValueError(f"unrecognized 1X2 outcome: {name}")
    if market_key == "spreads":
        if point is None:
            raise ValueError("spread outcome missing point")
        side = "HOME" if name == home_team else "AWAY" if name == away_team else None
        if side is None:
            raise ValueError(f"unrecognized spread team: {name}")
        return f"{side}@{float(point):g}"
    if market_key == "totals":
        if point is None:
            raise ValueError("total outcome missing point")
        side = name.upper()
        if side not in {"OVER", "UNDER"}:
            raise ValueError(f"unrecognized total selection: {name}")
        return f"{side}@{float(point):g}"
    return name.upper()


def normalize_the_odds_api_payload(events, event_map, retrieved_at_utc):
    """Normalize a v4 odds response using an explicit provider-event -> match map.

    Unmapped fixtures are reported separately. No fuzzy team-name matching occurs.
    """
    retrieved = _aware_utc(retrieved_at_utc, "retrieved_at_utc")
    rows, unmapped, event_metadata, issues = [], [], [], []
    for event in events:
        event_id = str(event.get("id", "")).strip()
        match_id = str(event_map.get(event_id, "")).strip()
        if not event_id:
            issues.append({"code": "missing_provider_event_id"})
            continue
        if not match_id:
            unmapped.append({
                "provider_event_id": event_id,
                "sport_key": event.get("sport_key"),
                "commence_time": event.get("commence_time"),
                "home_team": event.get("home_team"),
                "away_team": event.get("away_team"),
            })
            continue
        home, away = str(event.get("home_team", "")).strip(), str(event.get("away_team", "")).strip()
        if not home or not away or home == away:
            issues.append({"provider_event_id": event_id, "code": "invalid_event_teams"})
            continue
        try:
            kickoff = _aware_utc(event.get("commence_time"), "commence_time")
        except (TypeError, ValueError) as exc:
            issues.append({"provider_event_id": event_id, "code": "invalid_commence_time", "detail": str(exc)})
            continue
        event_metadata.append({
            "provider_event_id": event_id, "match_id": match_id,
            "sport_key": event.get("sport_key"), "commence_time": kickoff,
            "home_team": home, "away_team": away,
        })
        for bookmaker in event.get("bookmakers", []):
            book_key = str(bookmaker.get("key", "")).strip()
            book_title = str(bookmaker.get("title", book_key)).strip()
            if not book_key:
                issues.append({"provider_event_id": event_id, "code": "missing_bookmaker_key"})
                continue
            for market in bookmaker.get("markets", []):
                market_key = str(market.get("key", "")).strip().lower()
                if market_key not in {"h2h", "spreads", "totals"}:
                    continue
                try:
                    captured = _aware_utc(market.get("last_update") or bookmaker.get("last_update"),
                                          "market.last_update")
                except (TypeError, ValueError) as exc:
                    issues.append({"provider_event_id": event_id, "bookmaker": book_key,
                                   "market": market_key, "code": "invalid_market_timestamp",
                                   "detail": str(exc)})
                    continue
                normalized_market = {"h2h": "1x2", "spreads": "asian_handicap",
                                     "totals": "totals"}[market_key]
                for outcome in market.get("outcomes", []):
                    try:
                        selection = _market_selection(market_key, outcome, home, away)
                        price = _decimal_price(outcome.get("price"))
                    except (TypeError, ValueError) as exc:
                        issues.append({"provider_event_id": event_id, "bookmaker": book_key,
                                       "market": market_key, "code": "invalid_outcome",
                                       "detail": str(exc)})
                        continue
                    rows.append({
                        "match_id": match_id,
                        "captured_at_utc": captured,
                        "bookmaker": book_key,
                        "bookmaker_title": book_title,
                        "market": normalized_market,
                        "phase": "observed",
                        "selection": selection,
                        "decimal_odds": price,
                        "source_id": "the_odds_api_v4",
                        "provider_event_id": event_id,
                        "retrieved_at_utc": retrieved,
                        "kickoff_utc": kickoff,
                    })
    return {
        "rows": rows,
        "unmapped_events": unmapped,
        "event_metadata": event_metadata,
        "issues": issues,
        "retrieved_at_utc": retrieved,
    }

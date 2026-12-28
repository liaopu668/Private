"""Build auditable market observation timelines and explicitly derived phase proxies."""
from collections import defaultdict
from datetime import datetime, timezone


def _utc(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


def build_market_timelines(rows, kickoff_by_match, near_kickoff_minutes=60):
    """Group observations by match/bookmaker/market and derive non-official proxies.

    The output retains every distinct timestamp. 'first_observed_proxy' is not an
    official opening quote; 'last_pre_kickoff_proxy' is not an official close.
    """
    if near_kickoff_minutes < 0:
        raise ValueError("near_kickoff_minutes cannot be negative")
    grouped = defaultdict(lambda: defaultdict(dict))
    issues = []
    for index, row in enumerate(rows):
        try:
            match_id = str(row["match_id"])
            captured = _utc(row["captured_at_utc"])
            price = float(row["decimal_odds"])
            if price <= 1.0:
                raise ValueError("decimal odds must be greater than 1.0")
            if match_id not in kickoff_by_match or not kickoff_by_match[match_id]:
                issues.append({"row": index, "code": "missing_internal_kickoff", "match_id": match_id})
                continue
            kickoff = _utc(kickoff_by_match[match_id])
            key = (match_id, str(row["bookmaker"]), str(row["market"]))
            stamp = captured.isoformat().replace("+00:00", "Z")
            selection = str(row["selection"])
            prior = grouped[key][stamp].get(selection)
            if prior is not None and float(prior["decimal_odds"]) != price:
                issues.append({"row": index, "code": "same_timestamp_selection_conflict",
                               "match_id": match_id, "bookmaker": key[1],
                               "market": key[2], "captured_at_utc": stamp,
                               "selection": selection})
                continue
            grouped[key][stamp][selection] = {
                "selection": selection, "decimal_odds": price,
                "source_id": row.get("source_id", ""),
                "phase": row.get("phase", "observed"),
            }
        except (KeyError, TypeError, ValueError) as exc:
            issues.append({"row": index, "code": "invalid_observation", "detail": str(exc)})

    timelines = []
    near_window = near_kickoff_minutes * 60
    for key, snapshots in sorted(grouped.items()):
        match_id, bookmaker, market = key
        kickoff = _utc(kickoff_by_match[match_id])
        series = []
        for stamp, selections in sorted(snapshots.items(), key=lambda item: _utc(item[0])):
            captured = _utc(stamp)
            series.append({
                "captured_at_utc": stamp,
                "minutes_to_kickoff": round((kickoff - captured).total_seconds() / 60, 3),
                "temporal_class": "pre_kickoff" if captured < kickoff else "in_play_or_later",
                "selections": [selections[name] for name in sorted(selections)],
            })
        pre = [x for x in series if x["temporal_class"] == "pre_kickoff"]
        live = [x for x in series if x["temporal_class"] == "in_play_or_later"]
        first = series[0] if series else None
        last_pre = pre[-1] if pre else None
        near_pre = [x for x in pre if 0 <= x["minutes_to_kickoff"] <= near_window]
        timelines.append({
            "match_id": match_id, "bookmaker": bookmaker, "market": market,
            "kickoff_utc": kickoff.isoformat().replace("+00:00", "Z"),
            "observation_count": len(series),
            "first_observed_proxy": first,
            "last_pre_kickoff_proxy": last_pre,
            "near_kickoff_last_observed_proxy": near_pre[-1] if near_pre else None,
            "first_in_play_observed_proxy": live[0] if live else None,
            "last_in_play_observed_proxy": live[-1] if live else None,
            "phase_semantics": {
                "first_observed_proxy": "earliest retained observation; not official bookmaker opening",
                "last_pre_kickoff_proxy": "latest retained observation strictly before internal kickoff",
                "near_kickoff_last_observed_proxy": f"latest pre-kickoff observation within {near_kickoff_minutes} minutes",
                "in_play_observed_proxy": "observed timestamp at or after kickoff; not guaranteed to be in-play odds",
            },
            "series": series,
        })
    return {"timelines": timelines, "issues": issues}

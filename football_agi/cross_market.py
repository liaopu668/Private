"""Timestamp-aligned cross-market feature extraction.

Only same-match, same-bookmaker, pre-kickoff observations are joined. Market
timestamps may differ within a configurable tolerance; their skew is retained.
"""
from collections import defaultdict
from datetime import datetime, timezone
import math

from .market_analysis import snapshot_market_metrics


_MARKETS = ("1x2", "asian_handicap", "totals")


def _utc(value, field):
    if not value:
        raise ValueError(f"missing {field}")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include timezone")
    return parsed.astimezone(timezone.utc)


def _market_snapshot(rows, key):
    match_id, bookmaker, market, stamp = key
    by_selection = {}
    for row in rows:
        selection = str(row.get("selection", "")).strip().upper()
        price = float(row.get("decimal_odds"))
        if not selection or not math.isfinite(price) or price <= 1:
            raise ValueError("invalid selection or decimal odds")
        if selection in by_selection and by_selection[selection] != price:
            raise ValueError("conflicting same-timestamp market selection")
        by_selection[selection] = price
    required = {"1x2": {"H", "D", "A"},
                "asian_handicap": None, "totals": None}[market]
    if required and set(by_selection) != required:
        raise ValueError("1x2 snapshot must contain exactly H, D and A")
    if market == "asian_handicap":
        sides = {x.split("@", 1)[0] for x in by_selection if "@" in x}
        if sides != {"HOME", "AWAY"} or len(by_selection) < 2:
            raise ValueError("Asian handicap snapshot requires HOME and AWAY line selections")
    if market == "totals":
        sides = {x.split("@", 1)[0] for x in by_selection if "@" in x}
        if sides != {"OVER", "UNDER"} or len(by_selection) < 2:
            raise ValueError("totals snapshot requires OVER and UNDER line selections")
    return {
        "match_id": match_id, "bookmaker": bookmaker, "market": market,
        "captured_at_utc": stamp,
        "selections": sorted(by_selection),
        "odds": [by_selection[x] for x in sorted(by_selection)],
    }


def build_cross_market_features(rows, kickoff_by_match, max_skew_seconds=300):
    """Align 1X2, Asian handicap and totals observations for each fixture/book.

    The latest pre-kickoff 1X2 snapshot is the anchor. The nearest pre-kickoff
    snapshot for each other market is selected only if within max_skew_seconds.
    Missing markets are reported, never imputed. This creates descriptive features,
    not a betting signal or causal inference.
    """
    if not isinstance(max_skew_seconds, (int, float)) or max_skew_seconds < 0:
        raise ValueError("max_skew_seconds must be non-negative")
    grouped = defaultdict(list)
    issues = []
    for index, row in enumerate(rows):
        try:
            match_id = str(row["match_id"])
            bookmaker = str(row["bookmaker"]).strip()
            market = str(row["market"]).lower()
            if market not in _MARKETS or not bookmaker:
                continue
            captured = _utc(row.get("captured_at_utc"), "captured_at_utc")
            if match_id not in kickoff_by_match:
                issues.append({"row": index, "code": "missing_kickoff", "match_id": match_id})
                continue
            kickoff = _utc(kickoff_by_match[match_id], "kickoff")
            if captured >= kickoff:
                issues.append({"row": index, "code": "post_kickoff_excluded",
                               "match_id": match_id, "market": market})
                continue
            stamp = captured.isoformat().replace("+00:00", "Z")
            grouped[(match_id, bookmaker, market, stamp)].append(row)
        except (KeyError, TypeError, ValueError) as exc:
            issues.append({"row": index, "code": "invalid_observation", "detail": str(exc)})

    snapshots = defaultdict(list)
    for key, group in grouped.items():
        try:
            snapshots[(key[0], key[1], key[2])].append(_market_snapshot(group, key))
        except (TypeError, ValueError) as exc:
            issues.append({"code": "invalid_snapshot", "match_id": key[0],
                           "bookmaker": key[1], "market": key[2],
                           "captured_at_utc": key[3], "detail": str(exc)})

    features, exclusions = [], []
    anchors = []
    for key, values in snapshots.items():
        if key[2] == "1x2" and values:
            latest = max(values, key=lambda snap: _utc(snap["captured_at_utc"], "anchor timestamp"))
            anchors.append((key, latest))
    anchors.sort(key=lambda item: item[0])
    for (match_id, bookmaker, _), anchor in anchors:
        anchor_time = _utc(anchor["captured_at_utc"], "anchor timestamp")
        selected = {"1x2": anchor}
        offsets = {"1x2": 0.0}
        missing = []
        for market in ("asian_handicap", "totals"):
            candidates = snapshots.get((match_id, bookmaker, market), [])
            eligible = []
            for candidate in candidates:
                stamp = _utc(candidate["captured_at_utc"], "market timestamp")
                skew = abs((stamp - anchor_time).total_seconds())
                if skew <= max_skew_seconds:
                    eligible.append((skew, stamp, candidate))
            if not eligible:
                missing.append(market)
                continue
            skew, stamp, candidate = min(eligible, key=lambda x: (x[0], x[1]))
            selected[market] = candidate
            offsets[market] = (stamp - anchor_time).total_seconds()
        if missing:
            exclusions.append({"match_id": match_id, "bookmaker": bookmaker,
                               "anchor_at_utc": anchor["captured_at_utc"],
                               "missing_markets": missing,
                               "reason": "no same-book pre-kickoff snapshot within tolerance"})
            continue
        metrics = {market: snapshot_market_metrics(snap)
                   for market, snap in selected.items()}
        features.append({
            "match_id": match_id, "bookmaker": bookmaker,
            "anchor_at_utc": anchor["captured_at_utc"],
            "market_timestamps_utc": {m: s["captured_at_utc"] for m, s in selected.items()},
            "market_time_offsets_seconds": offsets,
            "max_market_time_skew_seconds": max(abs(x) for x in offsets.values()),
            "markets": {
                market: {
                    "overround": metrics[market]["overround"],
                    "de_vig_method": metrics[market]["de_vig_method"],
                    "selections": metrics[market]["selections"],
                    "selection_labels": selected[market]["selections"],
                } for market in _MARKETS
            },
            "alignment_policy": "same match + same bookmaker; nearest pre-kickoff market snapshots within tolerance",
            "interpretation": "descriptive cross-market alignment; not a value or profitability claim",
        })
    return {"features": features, "exclusions": exclusions, "issues": issues,
            "settings": {"max_skew_seconds": max_skew_seconds,
                         "anchor_market": "latest pre-kickoff 1x2"}}

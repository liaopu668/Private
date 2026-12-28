"""Auditable odds-market features; proportional de-vig only, not a betting signal."""
from collections import defaultdict
from statistics import mean, pstdev

from .odds_normalizer import normalize_decimal_odds


def _snapshot_map(snapshot):
    selections = snapshot.get("selections") or []
    odds = snapshot.get("odds") or []
    if len(selections) < 2 or len(selections) != len(odds):
        raise ValueError("snapshot requires at least two aligned selections and odds")
    labels = [str(x).strip().upper() for x in selections]
    if any(not x for x in labels) or len(set(labels)) != len(labels):
        raise ValueError("selection labels must be non-empty and unique")
    prices = [float(x) for x in odds]
    if any(x <= 1.0 for x in prices):
        raise ValueError("decimal odds must be greater than 1.0")
    return dict(zip(labels, prices))


def snapshot_market_metrics(snapshot):
    """Calculate raw implied probability, proportional no-vig probability and overround."""
    prices = _snapshot_map(snapshot)
    labels = sorted(prices)
    normalized = normalize_decimal_odds([prices[x] for x in labels])
    return {
        "match_id": snapshot.get("match_id"),
        "bookmaker": snapshot.get("bookmaker"),
        "market": str(snapshot.get("market", "")).lower(),
        "phase": snapshot.get("phase", "observed"),
        "captured_at_utc": snapshot.get("captured_at_utc"),
        "selections": {
            label: {
                "decimal_odds": prices[label],
                "raw_implied_probability": raw,
                "proportional_no_vig_probability": fair,
            }
            for label, raw, fair in zip(labels, normalized["raw_implied"],
                                        normalized["probabilities"])
        },
        "overround": normalized["overround"],
        "de_vig_method": "proportional",
        "limitations": "not Shin; selection labels/handicap lines must be aligned by caller",
    }


def compare_market_snapshots(first, last):
    """Compare two snapshots from the same match/book/market with identical selections."""
    for field in ("match_id", "bookmaker", "market"):
        if first.get(field) != last.get(field):
            raise ValueError(f"snapshots must share {field}")
    a, b = _snapshot_map(first), _snapshot_map(last)
    if set(a) != set(b):
        raise ValueError("selection/handicap line changed; compare only a matched line cohort")
    first_metrics = snapshot_market_metrics(first)
    last_metrics = snapshot_market_metrics(last)
    changes = {}
    for selection in sorted(a):
        p0 = first_metrics["selections"][selection]
        p1 = last_metrics["selections"][selection]
        changes[selection] = {
            "odds_absolute_change": b[selection] - a[selection],
            "odds_pct_change": (b[selection] / a[selection] - 1.0) * 100.0,
            "raw_implied_probability_change": (
                p1["raw_implied_probability"] - p0["raw_implied_probability"]),
            "no_vig_probability_change": (
                p1["proportional_no_vig_probability"] -
                p0["proportional_no_vig_probability"]),
        }
    return {
        "match_id": first.get("match_id"),
        "bookmaker": first.get("bookmaker"),
        "market": first.get("market"),
        "first_captured_at_utc": first.get("captured_at_utc"),
        "last_captured_at_utc": last.get("captured_at_utc"),
        "first_overround": first_metrics["overround"],
        "last_overround": last_metrics["overround"],
        "overround_change": last_metrics["overround"] - first_metrics["overround"],
        "selection_changes": changes,
        "interpretation": "descriptive movement only; not evidence of informed money or outcome causality",
    }


def cross_bookmaker_consensus(snapshots):
    """Summarize contemporaneous, same-market/same-line bookmaker dispersion.

    Caller must supply a matched cohort with equivalent capture times and market lines.
    No bookmaker is designated as a sharp/reference book.
    """
    if len(snapshots) < 2:
        raise ValueError("at least two bookmakers are required")
    first = snapshots[0]
    base = _snapshot_map(first)
    for snapshot in snapshots[1:]:
        for field in ("match_id", "market", "captured_at_utc"):
            if snapshot.get(field) != first.get(field):
                raise ValueError(f"consensus cohort must share {field}")
        if snapshot.get("bookmaker") == first.get("bookmaker"):
            raise ValueError("consensus cohort must contain distinct bookmakers")
        if set(_snapshot_map(snapshot)) != set(base):
            raise ValueError("consensus cohort must have identical selections and lines")
    bookmaker_ids = [str(s.get("bookmaker", "")) for s in snapshots]
    if any(not x for x in bookmaker_ids) or len(set(bookmaker_ids)) != len(bookmaker_ids):
        raise ValueError("consensus cohort requires distinct non-empty bookmaker identifiers")
    per_book = [snapshot_market_metrics(s) for s in snapshots]
    output = {}
    for selection in sorted(base):
        values = [m["selections"][selection]["proportional_no_vig_probability"]
                  for m in per_book]
        output[selection] = {
            "mean_no_vig_probability": mean(values),
            "population_stddev": pstdev(values),
            "range": max(values) - min(values),
            "bookmaker_count": len(values),
        }
    return {
        "match_id": first.get("match_id"),
        "market": first.get("market"),
        "captured_at_utc": first.get("captured_at_utc"),
        "bookmaker_count": len(snapshots),
        "selection_dispersion": output,
        "interpretation": "cross-book dispersion; not a claim of market inefficiency or betting value",
    }

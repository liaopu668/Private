"""V73 explain price movement descriptively, never as inferred bookmaker intent."""
from math import isfinite


def compare_market_quotes(quotes, max_age_seconds=None):
    """Compare timestamped decimal quotes by book/selection.

    Each quote: bookmaker, selection, odds, captured_at_epoch, phase.
    Only pre-match snapshots are compared. No cause or intent is asserted.
    """
    grouped = {}
    for q in quotes:
        if q.get("phase") != "pre_match":
            continue
        book, selection = q.get("bookmaker"), q.get("selection")
        odds, stamp = q.get("odds"), q.get("captured_at_epoch")
        if not book or not selection or not isinstance(odds, (int, float)) or odds <= 1:
            continue
        if not isinstance(stamp, (int, float)) or not isfinite(stamp):
            continue
        grouped.setdefault((book, selection), []).append((stamp, float(odds)))
    changes = []
    for (book, selection), points in grouped.items():
        points.sort()
        if len(points) < 2:
            continue
        first, last = points[0], points[-1]
        if last[0] <= first[0]:
            continue
        if max_age_seconds is not None and last[0] - first[0] > max_age_seconds:
            continue
        changes.append({
            "bookmaker": book, "selection": selection,
            "opening_observed_odds": first[1], "latest_observed_odds": last[1],
            "delta": last[1] - first[1],
            "direction": "shortening" if last[1] < first[1] else
                         "drifting" if last[1] > first[1] else "unchanged",
            "observations": len(points),
            "cause": "undetermined",
            "alternative_explanations_to_test": [
                "new team news", "liquidity or exposure change",
                "market-wide repricing", "stale or asynchronous quote",
                "bookmaker-specific margin adjustment"
            ],
            "bookmaker_intent_inferred": False,
        })
    return changes

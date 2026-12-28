"""V79 event-window market association study; explicitly non-causal."""
from math import log


def study_market_event(quotes, event_epoch, window_seconds, kickoff_epoch=None):
    if window_seconds <= 0:
        raise ValueError("window_seconds must be positive")
    grouped = {}
    for q in quotes:
        if q.get("phase") != "pre_match":
            continue
        t, odds = q.get("captured_at_epoch"), q.get("odds")
        if not isinstance(t, (int, float)) or not isinstance(odds, (int, float)) or odds <= 1:
            continue
        if kickoff_epoch is not None and t >= kickoff_epoch:
            continue
        if abs(t-event_epoch) > window_seconds:
            continue
        grouped.setdefault((q.get("bookmaker"), q.get("selection")), []).append((t, odds))
    rows = []
    for (bookmaker, selection), points in grouped.items():
        before = [x for x in points if x[0] < event_epoch]
        after = [x for x in points if x[0] >= event_epoch]
        if not before or not after:
            continue
        pre, post = max(before), min(after)
        rows.append({
            "bookmaker": bookmaker, "selection": selection,
            "pre_event_odds": pre[1], "post_event_odds": post[1],
            "log_odds_change": log(post[1]/pre[1]),
            "pre_timestamp": pre[0], "post_timestamp": post[0],
        })
    return {
        "event_epoch": event_epoch, "window_seconds": window_seconds,
        "comparisons": rows, "comparison_count": len(rows),
        "interpretation": "temporal_association_only",
        "causality_established": False,
        "confounders_not_resolved": [
            "simultaneous team news", "market-wide movement", "liquidity",
            "bookmaker margin changes", "quote latency"
        ],
    }

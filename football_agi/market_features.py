"""Market snapshots: implied probabilities and selection-aligned movement."""
from .odds_normalizer import normalize_decimal_odds

def _selection_map(snapshot):
    selections, odds = snapshot.get("selections"), snapshot.get("odds")
    if not selections or not odds or len(selections) != len(odds):
        raise ValueError("snapshot requires equally sized selections and odds")
    if len(set(selections)) != len(selections):
        raise ValueError("snapshot selections must be unique")
    return {str(s): float(p) for s, p in zip(selections, odds)}

def market_snapshot_features(snapshot):
    mapped = _selection_map(snapshot)
    labels = list(mapped)
    normalized = normalize_decimal_odds([mapped[x] for x in labels])
    return {"captured_at_utc": snapshot["captured_at_utc"], "market": snapshot["market"],
            "phase": snapshot["phase"], "selections": labels, "overround": normalized["overround"],
            "probabilities": dict(zip(labels, normalized["probabilities"]))}

def opening_to_latest(open_snapshot, latest_snapshot):
    for field in ("match_id", "market", "bookmaker"):
        if open_snapshot.get(field) != latest_snapshot.get(field):
            raise ValueError(f"snapshots must share {field}")
    if open_snapshot["captured_at_utc"] > latest_snapshot["captured_at_utc"]:
        raise ValueError("opening snapshot must not be later than latest snapshot")
    opening, latest = _selection_map(open_snapshot), _selection_map(latest_snapshot)
    if set(opening) != set(latest):
        raise ValueError("selection set changed; cannot compare snapshots")
    keys = sorted(opening)
    a = normalize_decimal_odds([opening[k] for k in keys])["probabilities"]
    b = normalize_decimal_odds([latest[k] for k in keys])["probabilities"]
    return {k: y - x for k, x, y in zip(keys, a, b)}

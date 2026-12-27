"""Market snapshots: implied probabilities and opening-to-latest movement."""
from .odds_normalizer import normalize_decimal_odds


def market_snapshot_features(snapshot):
    normalized = normalize_decimal_odds(snapshot["odds"])
    return {
        "captured_at_utc": snapshot["captured_at_utc"],
        "market": snapshot["market"],
        "phase": snapshot["phase"],
        "overround": normalized["overround"],
        "probabilities": normalized["probabilities"],
    }


def opening_to_latest(open_snapshot, latest_snapshot):
    if open_snapshot["market"] != latest_snapshot["market"]:
        raise ValueError("snapshots must describe the same market")
    if open_snapshot["captured_at_utc"] > latest_snapshot["captured_at_utc"]:
        raise ValueError("opening snapshot must not be later than latest snapshot")
    a = normalize_decimal_odds(open_snapshot["odds"])["probabilities"]
    b = normalize_decimal_odds(latest_snapshot["odds"])["probabilities"]
    if len(a) != len(b):
        raise ValueError("selection count changed; align selections before comparison")
    return tuple(y - x for x, y in zip(a, b))

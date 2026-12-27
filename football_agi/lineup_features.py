"""Timestamp-aware lineup and absence feature extraction."""
def summarize_lineup(snapshot, kickoff_utc, team_name, key_player_weights=None):
    if snapshot["published_at_utc"] >= kickoff_utc:
        raise ValueError("lineup information published at/after kickoff is leakage")
    if snapshot["team"] != team_name:
        raise ValueError("lineup team mismatch")
    weights = key_player_weights or {}
    players = snapshot.get("players", [])
    expected = sum(weights.get(p["player_id"], 0.0) for p in players)
    missing = sum(weights.get(p["player_id"], 0.0) for p in snapshot.get("absent", []))
    total_weight = sum(weights.values())
    return {
        "lineup_known": bool(players),
        "weighted_strength": expected / total_weight if total_weight else 0.0,
        "weighted_absence": missing / total_weight if total_weight else 0.0,
        "formation": snapshot.get("formation"),
    }

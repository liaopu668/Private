"""Settlement-aware Asian handicap and totals analytics.

Probabilities are derived from a supplied normalized score matrix. Odds movement is
kept separate from line movement; this module does not infer value or profitability.
"""
import math
import re


_OUTCOME_ORDER = ("full_win", "half_win", "push", "half_loss", "full_loss")


def _validate_matrix(score_matrix):
    if not score_matrix or not isinstance(score_matrix, (list, tuple)):
        raise ValueError("score_matrix must be a non-empty square matrix")
    n = len(score_matrix)
    rows = []
    for row in score_matrix:
        if not isinstance(row, (list, tuple)) or len(row) != n:
            raise ValueError("score_matrix must be square")
        values = [float(x) for x in row]
        if any(not math.isfinite(x) or x < 0 for x in values):
            raise ValueError("score probabilities must be finite and non-negative")
        rows.append(values)
    total = sum(sum(row) for row in rows)
    if total <= 0:
        raise ValueError("score_matrix must have positive probability mass")
    return [[x / total for x in row] for row in rows]


def _split_quarter_line(line):
    value = float(line)
    if not math.isfinite(value):
        raise ValueError("line must be finite")
    doubled = round(value * 2)
    if abs(value * 2 - doubled) > 1e-8:
        raise ValueError("Asian lines must use integer, half, or quarter increments")
    if doubled % 2 == 0:
        return (value,)
    # Odd half-step values are already .5 lines; .25/.75 values split
    # into the adjacent integer/half lines.
    return (value,)


def _settlement_units(difference):
    if difference > 1e-9:
        return 1.0
    if difference < -1e-9:
        return -1.0
    return 0.0


def _line_components(line):
    value = float(line)
    quarter = round(value * 4)
    if abs(value * 4 - quarter) > 1e-8:
        raise ValueError("Asian lines must use quarter-goal increments")
    if quarter % 2 == 0:
        return (value,)
    lower = math.floor(value * 2) / 2
    upper = lower + 0.5
    return (lower, upper)


def _outcome_bucket(net_units):
    if net_units > 0.75:
        return "full_win"
    if net_units > 0.25:
        return "half_win"
    if net_units >= -0.25:
        return "push"
    if net_units >= -0.75:
        return "half_loss"
    return "full_loss"


def settlement_probabilities(score_matrix, market, selection, line):
    """Return full/half win, push, half/full loss mass for one selection.

    For Asian handicap, selection is HOME or AWAY and difference is the selected
    team's goal margin plus its quoted handicap. For totals, selection is OVER or
    UNDER and difference is total goals minus the total line (sign reversed for
    UNDER). Quarter lines split stake equally across adjacent half-goal lines.
    """
    matrix = _validate_matrix(score_matrix)
    market = str(market).strip().lower()
    selection = str(selection).strip().upper()
    if market not in {"asian_handicap", "totals"}:
        raise ValueError("market must be asian_handicap or totals")
    allowed = {"HOME", "AWAY"} if market == "asian_handicap" else {"OVER", "UNDER"}
    if selection not in allowed:
        raise ValueError(f"selection must be one of {sorted(allowed)}")
    components = _line_components(line)
    buckets = {key: 0.0 for key in _OUTCOME_ORDER}
    for home, row in enumerate(matrix):
        for away, probability in enumerate(row):
            if market == "asian_handicap":
                base = home - away if selection == "HOME" else away - home
                differences = [base + component for component in components]
            else:
                base = home + away
                differences = [(base - component) * (1 if selection == "OVER" else -1)
                               for component in components]
            net_units = sum(_settlement_units(x) for x in differences) / len(differences)
            buckets[_outcome_bucket(net_units)] += probability
    return {
        "market": market, "selection": selection, "line": float(line),
        "probabilities": buckets,
        "probability_sum": sum(buckets.values()),
        "line_components": list(components),
        "settlement_model": "equal-stake split for quarter lines; score-matrix mass",
    }


_LINE_RE = re.compile(r"^(HOME|AWAY|OVER|UNDER)@(-?\\d+(?:\\.\\d+)?)$")


def _parse_snapshot(snapshot):
    selections = snapshot.get("selections") or []
    odds = snapshot.get("odds") or []
    if len(selections) != len(odds) or not selections:
        raise ValueError("snapshot requires aligned selections and odds")
    parsed = {}
    for label, price in zip(selections, odds):
        match = _LINE_RE.fullmatch(str(label).strip().upper())
        if not match:
            raise ValueError(f"invalid line selection: {label}")
        side, raw_line = match.groups()
        value = float(price)
        if not math.isfinite(value) or value <= 1:
            raise ValueError("decimal odds must be finite and greater than 1")
        key = (side, float(raw_line))
        if key in parsed:
            raise ValueError("duplicate side/line selection")
        parsed[key] = value
    return parsed


def compare_handicap_totals_snapshots(first, last):
    """Separate line movement from price movement on exactly matched side/line pairs."""
    for field in ("match_id", "bookmaker", "market"):
        if first.get(field) != last.get(field):
            raise ValueError(f"snapshots must share {field}")
    market = str(first.get("market", "")).lower()
    if market not in {"asian_handicap", "totals"}:
        raise ValueError("market must be asian_handicap or totals")
    a, b = _parse_snapshot(first), _parse_snapshot(last)
    sides_a = {side for side, _ in a}
    sides_b = {side for side, _ in b}
    if sides_a != sides_b:
        raise ValueError("both snapshots must contain the same market sides")
    line_changes = {}
    for side in sorted(sides_a):
        lines_a = sorted(line for s, line in a if s == side)
        lines_b = sorted(line for s, line in b if s == side)
        line_changes[side] = {
            "first_lines": lines_a, "last_lines": lines_b,
            "line_set_changed": lines_a != lines_b,
            "matched_line_price_changes": {
                str(line): {
                    "first_odds": a[(side, line)], "last_odds": b[(side, line)],
                    "odds_absolute_change": b[(side, line)] - a[(side, line)],
                    "odds_pct_change": (b[(side, line)] / a[(side, line)] - 1) * 100,
                } for line in sorted(set(lines_a) & set(lines_b))
            },
        }
    return {
        "match_id": first.get("match_id"), "bookmaker": first.get("bookmaker"),
        "market": market, "first_captured_at_utc": first.get("captured_at_utc"),
        "last_captured_at_utc": last.get("captured_at_utc"),
        "line_movement": line_changes,
        "interpretation": "line changes and matched-line price changes are distinct descriptive signals",
    }

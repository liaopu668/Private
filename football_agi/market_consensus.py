"""Pre-kickoff, multi-bookmaker 1X2 consensus with strict temporal controls."""
from collections import defaultdict
from datetime import datetime, timezone
import math
from statistics import median

from .odds_normalizer import normalize_decimal_odds


_SELECTIONS = {
    "H": "H", "HOME": "H", "1": "H",
    "D": "D", "DRAW": "D", "X": "D",
    "A": "A", "AWAY": "A", "2": "A",
}


def _utc(value):
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _hda_probabilities(snapshot):
    selected = {}
    selections, odds = snapshot.get("selections", []), snapshot.get("odds", [])
    if len(selections) != len(odds):
        raise ValueError("selection and odds lengths differ")
    for label, price in zip(selections, odds):
        key = _SELECTIONS.get(str(label).strip().upper())
        if key is None or key in selected:
            raise ValueError("ambiguous or duplicate 1X2 selection")
        selected[key] = float(price)
    if set(selected) != {"H", "D", "A"}:
        raise ValueError("snapshot must contain exactly H/D/A")
    if any(not math.isfinite(price) or price <= 1.0 for price in selected.values()):
        raise ValueError("decimal odds must be finite and greater than 1.0")
    normalized = normalize_decimal_odds(
        (selected["H"], selected["D"], selected["A"]))
    return dict(zip(("H", "D", "A"), normalized["probabilities"]))


def align_pre_kickoff_market_consensus(matches, odds_snapshots, phase,
                                       min_bookmakers=2, max_age_hours=None):
    """Attach componentwise-median no-vig probabilities from latest quote per book.

    Only quotes strictly before a verified kickoff are eligible. Quotes older than
    max_age_hours are excluded when that optional freshness bound is supplied.
    Median probabilities are renormalized to sum to one.
    """
    if min_bookmakers < 2:
        raise ValueError("min_bookmakers must be at least 2")
    if max_age_hours is not None and max_age_hours <= 0:
        raise ValueError("max_age_hours must be positive")
    by_match_book = defaultdict(list)
    for snapshot in odds_snapshots:
        if str(snapshot.get("market", "")).strip().lower() != "1x2":
            continue
        if str(snapshot.get("phase", "")).strip().lower() != phase.lower():
            continue
        by_match_book[(snapshot.get("match_id"), snapshot.get("bookmaker"))].append(snapshot)

    consensus, audit = {}, {}
    for match in matches:
        match_id = match["match_id"]
        kickoff_value = match.get("kickoff_utc")
        if kickoff_value is None:
            continue
        kickoff = _utc(kickoff_value)
        book_probs, used = {}, []
        for (candidate_id, bookmaker), snapshots in by_match_book.items():
            if candidate_id != match_id or not bookmaker:
                continue
            eligible = []
            for snapshot in snapshots:
                try:
                    captured = _utc(snapshot["captured_at_utc"])
                except (KeyError, TypeError, ValueError):
                    continue
                if captured < kickoff:
                    age_hours = (kickoff - captured).total_seconds() / 3600.0
                    if max_age_hours is None or age_hours <= max_age_hours:
                        eligible.append((captured, snapshot))
            if not eligible:
                continue
            _, latest = max(eligible, key=lambda pair: pair[0])
            try:
                book_probs[str(bookmaker)] = _hda_probabilities(latest)
                used.append({
                    "bookmaker": str(bookmaker),
                    "captured_at_utc": _utc(latest["captured_at_utc"]).isoformat().replace("+00:00", "Z"),
                    "age_minutes": round((kickoff - _utc(latest["captured_at_utc"])).total_seconds() / 60, 3),
                })
            except (KeyError, TypeError, ValueError):
                continue
        if len(book_probs) < min_bookmakers:
            continue
        medians = {
            key: median([values[key] for values in book_probs.values()])
            for key in ("H", "D", "A")
        }
        total = sum(medians.values())
        if total <= 0:
            continue
        consensus[match_id] = tuple(medians[key] / total for key in ("H", "D", "A"))
        used.sort(key=lambda item: item["bookmaker"])
        audit[match_id] = {
            "bookmaker_count": len(used),
            "bookmakers": used,
            "oldest_quote_age_minutes": max(x["age_minutes"] for x in used),
            "newest_quote_age_minutes": min(x["age_minutes"] for x in used),
            "aggregation": "componentwise_median_then_renormalize",
            "eligibility": "latest valid quote per bookmaker strictly before kickoff",
        }
    return {"probabilities": consensus, "audit": audit}

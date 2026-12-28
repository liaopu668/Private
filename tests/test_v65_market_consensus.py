from datetime import datetime, timedelta, timezone

import pytest

from football_agi.market_consensus import align_pre_kickoff_market_consensus


KICKOFF = datetime(2026, 12, 30, 15, tzinfo=timezone.utc)


def _quote(book, captured, odds=(2.0, 3.4, 4.0), phase="observed"):
    return {
        "match_id": "m1", "bookmaker": book, "market": "1x2", "phase": phase,
        "captured_at_utc": captured, "selections": ["H", "D", "A"],
        "odds": list(odds),
    }


def test_consensus_uses_latest_pre_kickoff_quote_per_book():
    matches = [{"match_id": "m1", "kickoff_utc": KICKOFF}]
    odds = [
        _quote("A", KICKOFF - timedelta(hours=3), (2.2, 3.2, 3.8)),
        _quote("A", KICKOFF - timedelta(minutes=20), (2.0, 3.4, 4.0)),
        _quote("B", KICKOFF - timedelta(minutes=10), (1.9, 3.5, 4.2)),
        _quote("C", KICKOFF + timedelta(minutes=1), (1.5, 4.0, 6.0)),
    ]
    result = align_pre_kickoff_market_consensus(matches, odds, "observed")
    assert result["audit"]["m1"]["bookmaker_count"] == 2
    assert len(result["probabilities"]["m1"]) == 3
    assert sum(result["probabilities"]["m1"]) == pytest.approx(1.0)
    assert {x["bookmaker"] for x in result["audit"]["m1"]["bookmakers"]} == {"A", "B"}


def test_consensus_requires_multiple_valid_books():
    result = align_pre_kickoff_market_consensus(
        [{"match_id": "m1", "kickoff_utc": KICKOFF}],
        [_quote("A", KICKOFF - timedelta(minutes=10))], "observed")
    assert result["probabilities"] == {}


def test_consensus_excludes_date_only_or_missing_kickoff():
    result = align_pre_kickoff_market_consensus(
        [{"match_id": "m1", "kickoff_utc": None}],
        [_quote("A", KICKOFF - timedelta(minutes=10)),
         _quote("B", KICKOFF - timedelta(minutes=10))], "observed")
    assert result["probabilities"] == {}


def test_consensus_applies_optional_freshness_limit():
    result = align_pre_kickoff_market_consensus(
        [{"match_id": "m1", "kickoff_utc": KICKOFF}],
        [_quote("A", KICKOFF - timedelta(days=3)),
         _quote("B", KICKOFF - timedelta(days=2))],
        "observed", max_age_hours=24)
    assert result["probabilities"] == {}


def test_consensus_rejects_naive_kickoff():
    with pytest.raises(ValueError, match="timezone-aware"):
        align_pre_kickoff_market_consensus(
            [{"match_id": "m1", "kickoff_utc": datetime(2026, 12, 30, 15)}],
            [], "observed")


def test_consensus_requires_exact_phase():
    result = align_pre_kickoff_market_consensus(
        [{"match_id": "m1", "kickoff_utc": KICKOFF}],
        [_quote("A", KICKOFF - timedelta(minutes=10), phase="opening"),
         _quote("B", KICKOFF - timedelta(minutes=10), phase="closing")],
        "observed")
    assert result["probabilities"] == {}

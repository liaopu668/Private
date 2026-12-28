from datetime import datetime, timezone, timedelta

import pytest

from football_agi.reasoning import Evidence, Hypothesis, ReasoningLedger


T0 = "2026-12-28T00:00:00Z"


def _evidence(eid="e1", **kwargs):
    values = dict(
        evidence_id=eid, kind="fact", statement="Confirmed match fact",
        source="official_source", source_timestamp=T0, observed_at=T0,
        confidence=0.95, reliability=0.95, phase="pre_match",
        scope="match:abc", status="verified",
    )
    values.update(kwargs)
    return Evidence(**values)


def _ledger():
    return ReasoningLedger("abc", "pre_match", "2026-12-28T01:00:00Z")


def test_evidence_and_hypothesis_are_auditable():
    ledger = _ledger()
    ledger.add_evidence(_evidence())
    ledger.add_hypothesis(Hypothesis(
        "h1", "Home side may exploit right-channel space",
        ["Opponent's right-back is confirmed fit and starts"],
    ))
    ledger.link_evidence("h1", "e1", "supports")
    result = ledger.evaluate("h1")
    assert result["status"] == "supported"
    exported = ledger.to_dict()
    assert exported["probability_mutation"] is False
    assert exported["evidence"][0]["source"] == "official_source"


def test_contradictory_evidence_is_not_hidden():
    ledger = _ledger()
    ledger.add_evidence(_evidence("support"))
    ledger.add_evidence(_evidence(
        "counter", statement="Conflicting verified report",
        confidence=0.9, reliability=0.9,
    ))
    ledger.add_hypothesis(Hypothesis("h", "Hypothesis", ["Clear counterexample"]))
    ledger.link_evidence("h", "support", "supports")
    ledger.link_evidence("h", "counter", "contradicts")
    assert ledger.evaluate("h")["status"] == "conflicted"


def test_pre_match_rejects_in_play_and_future_information():
    ledger = _ledger()
    with pytest.raises(ValueError):
        ledger.add_evidence(_evidence("live", phase="in_play"))
    with pytest.raises(ValueError):
        ledger.add_evidence(_evidence(
            "future", observed_at="2026-12-28T02:00:00Z"
        ))


def test_assumption_is_not_mislabelled_as_verified_fact():
    ledger = _ledger()
    with pytest.raises(ValueError):
        ledger.add_evidence(_evidence(kind="fact", status="reported"))


def test_inference_requires_existing_premises_and_cutoff():
    ledger = _ledger()
    ledger.add_evidence(_evidence())
    with pytest.raises(KeyError):
        ledger.record_inference("i1", "Conclusion", ["missing"], "rule", 0.2, T0)
    record = ledger.record_inference("i1", "Conclusion", ["e1"], "rule", 0.2, T0)
    assert record["premise_evidence_ids"] == ["e1"]

from datetime import datetime, timezone

import pytest

from football_agi.reasoning import Evidence, Hypothesis, ReasoningLedger
from football_agi.evidence_intake import EvidenceSourcePolicy, ingest_evidence
from football_agi.hypothesis_validation import evaluate_hypothesis_predictions
from football_agi.market_event_study import study_market_event
from football_agi.paired_evaluation import compare_paired_predictions
from football_agi.selective_validation import fit_abstention_threshold, apply_abstention_threshold
from football_agi.phase_pipeline import PhasePrediction, build_phase_report


T0 = "2026-12-28T10:00:00Z"
KICKOFF = "2026-12-28T12:00:00Z"


def ev(eid="e1", source="official", phase="pre_match", observed=T0):
    return Evidence(eid, "fact", "Verified event", source, T0, observed,
                    .95, .9, phase, "match:m1", "verified")


def test_v77_source_registry_separates_storage_from_training_rights():
    policy = {"official": EvidenceSourcePolicy(
        "official", "tier_1", .95, True, False, "internal review ref")}
    out = ingest_evidence([ev()], policy, "pre_match", KICKOFF)
    assert out["accepted_count"] == 1
    assert out["training_eligible_count"] == 0
    denied = ingest_evidence([ev(source="unknown")], policy, "pre_match", KICKOFF)
    assert denied["quarantined_count"] == 1
    mismatched = {"official": EvidenceSourcePolicy(
        "different_source", "tier_1", .95, True, True)}
    rejected = ingest_evidence([ev()], mismatched, "pre_match", KICKOFF)
    assert rejected["quarantined_count"] == 1


def test_v77_future_and_later_phase_evidence_quarantined():
    policy = {"official": EvidenceSourcePolicy("official", "tier_1", .9, True, True)}
    out = ingest_evidence([
        ev("future", observed="2026-12-28T13:00:00Z"),
        ev("live", phase="in_play"),
    ], policy, "pre_match", KICKOFF)
    assert out["accepted_count"] == 0
    assert out["quarantined_count"] == 2


def test_v78_hypothesis_validation_joins_exact_keys():
    pred = [{"match_id":"m1","hypothesis_id":"h1","probability_true":.8},
            {"match_id":"m2","hypothesis_id":"h1","probability_true":.2}]
    labels = [{"match_id":"m1","hypothesis_id":"h1","outcome_true":True},
              {"match_id":"m2","hypothesis_id":"h1","outcome_true":False}]
    out = evaluate_hypothesis_predictions(pred, labels)
    assert out["n"] == 2 and out["brier_score"] == pytest.approx(.04)
    with pytest.raises(ValueError):
        evaluate_hypothesis_predictions(pred, labels[:1])


def test_v79_event_study_reports_association_not_causality():
    quotes = [
        {"bookmaker":"A","selection":"H","odds":2.0,"captured_at_epoch":90,"phase":"pre_match"},
        {"bookmaker":"A","selection":"H","odds":1.8,"captured_at_epoch":110,"phase":"pre_match"},
        {"bookmaker":"A","selection":"H","odds":1.5,"captured_at_epoch":120,"phase":"in_play"},
    ]
    out = study_market_event(quotes, 100, 30, kickoff_epoch=115)
    assert out["comparison_count"] == 1
    assert out["causality_established"] is False
    assert out["comparisons"][0]["post_event_odds"] == 1.8


def test_v80_paired_comparison_requires_same_fixture_set():
    base = [{"match_id":"m1","probabilities":[.6,.2,.2]},
            {"match_id":"m2","probabilities":[.2,.5,.3]}]
    cand = [{"match_id":"m1","probabilities":[.55,.25,.2]},
            {"match_id":"m2","probabilities":[.2,.5,.3]}]
    outcomes = [{"match_id":"m1","outcome":0},{"match_id":"m2","outcome":1}]
    out = compare_paired_predictions(base, cand, outcomes)
    assert out["baseline"]["n"] == 2
    with pytest.raises(ValueError):
        compare_paired_predictions(base, cand[:1], outcomes)


def test_v81_threshold_fit_on_validation_and_abstains_without_rewriting_probs():
    rows = [
        {"match_id":"m1","confidence":.9,"probabilities":[.8,.1,.1],"outcome":0},
        {"match_id":"m2","confidence":.4,"probabilities":[.2,.7,.1],"outcome":0},
        {"match_id":"m3","confidence":.8,"probabilities":[.7,.2,.1],"outcome":0},
    ]
    policy = fit_abstention_threshold(rows, min_coverage=.5)
    applied = apply_abstention_threshold(rows, policy)
    assert policy["fitted_on"] == "validation_only"
    assert sum(x["status"] == "reviewable" for x in applied) >= 2
    assert applied[0]["probabilities"] == rows[0]["probabilities"]


def test_v82_requires_new_phase_ledger_and_current_phase_prediction():
    cutoff = "2026-12-28T10:30:00Z"
    ledger = ReasoningLedger("m1", "pre_match", cutoff)
    ledger.add_evidence(ev())
    prediction = PhasePrediction("m1", "pre_match", cutoff, (.5,.25,.25))
    report = build_phase_report("m1", KICKOFF, "pre_match", cutoff,
                                prediction, ledger, [ev()], [])
    assert report["phase_isolated"] is True
    assert report["probabilities_1x2"] == [.5,.25,.25]
    assert report["decision_status"] == "reviewable"  # source is present; no bet recommendation implied

    with pytest.raises(ValueError, match="duplicate evidence_id"):
        build_phase_report("m1", KICKOFF, "pre_match", cutoff,
                           prediction, ledger, [ev(), ev()], [])

    stale_prediction = PhasePrediction("m1", "pre_match", "2026-12-28T10:00:00Z", (.5,.25,.25))
    with pytest.raises(ValueError):
        build_phase_report("m1", KICKOFF, "pre_match", cutoff,
                           stale_prediction, ledger, [ev()], [])


def test_v82_in_play_cannot_use_pre_match_ledger():
    cutoff = "2026-12-28T12:15:00Z"
    ledger = ReasoningLedger("m1", "pre_match", "2026-12-28T11:00:00Z")
    pred = PhasePrediction("m1", "in_play", cutoff, (.4,.3,.3))
    with pytest.raises(ValueError):
        build_phase_report("m1", KICKOFF, "in_play", cutoff,
                           pred, ledger, [], [])

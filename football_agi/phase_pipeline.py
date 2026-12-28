"""V82 phase-isolated orchestration for pre-match, lineup and in-play reports."""
from dataclasses import dataclass
from datetime import datetime, timezone

from .adversarial_review import review_decision
from .decision_report import build_decision_report
from .reasoning import _timestamp


PHASE_ORDER = {"pre_match": 0, "lineup": 1, "in_play": 2}


@dataclass(frozen=True)
class PhasePrediction:
    match_id: str
    phase: str
    generated_at: str
    probabilities_1x2: tuple


def build_phase_report(match_id, kickoff_utc, phase, cutoff, prediction,
                       ledger, evidence, hypotheses, tactical=None, squad=None,
                       market=None, scenarios=None, max_evidence_age_seconds=None):
    kickoff = _timestamp(kickoff_utc, "kickoff_utc")
    cutoff_dt = _timestamp(cutoff, "cutoff")
    generated = _timestamp(prediction.generated_at, "prediction.generated_at")
    if phase not in PHASE_ORDER:
        raise ValueError("invalid phase")
    if prediction.match_id != match_id or prediction.phase != phase:
        raise ValueError("prediction match and phase must match request")
    if ledger.match_id != match_id or ledger.phase != phase:
        raise ValueError("a separate reasoning ledger is required for each phase")
    if abs((ledger.cutoff-cutoff_dt).total_seconds()) > 1e-6:
        raise ValueError("ledger cutoff does not match phase cutoff")
    if generated < cutoff_dt:
        raise ValueError("phase prediction must be generated at or after its cutoff")
    if phase in {"pre_match", "lineup"} and cutoff_dt >= kickoff:
        raise ValueError("pre-kickoff phase cutoff must be before kickoff")
    if phase == "in_play" and cutoff_dt < kickoff:
        raise ValueError("in-play cutoff cannot precede kickoff")
    supplied_ids = [item.evidence_id for item in evidence]
    if len(supplied_ids) != len(set(supplied_ids)):
        raise ValueError("duplicate evidence_id in phase evidence")
    ledger_evidence_ids = {item.evidence_id for item in ledger.evidence.values()}
    supplied_evidence_ids = set(supplied_ids)
    if ledger_evidence_ids != supplied_evidence_ids:
        raise ValueError("phase evidence must exactly match the phase ledger")
    for item in evidence:
        if _timestamp(item.source_timestamp, "source_timestamp") > cutoff_dt:
            raise ValueError("phase source timestamp exceeds cutoff")
        if _timestamp(item.observed_at, "observed_at") > cutoff_dt:
            raise ValueError("phase evidence observed after cutoff")
        if phase == "pre_match" and item.phase != "pre_match":
            raise ValueError("pre-match phase cannot reuse later-phase evidence")
        if phase == "lineup" and item.phase == "in_play":
            raise ValueError("lineup phase cannot reuse in-play evidence")
    gate = review_decision(
        evidence, hypotheses, now=cutoff_dt,
        max_age_seconds=max_evidence_age_seconds,
    )
    report = build_decision_report(
        match_id, phase, prediction.probabilities_1x2, ledger.to_dict(),
        tactical=tactical, squad=squad, market=market, scenarios=scenarios,
        adversarial=gate,
    )
    report["phase_prediction_generated_at"] = generated.isoformat()
    report["phase_isolated"] = True
    return report

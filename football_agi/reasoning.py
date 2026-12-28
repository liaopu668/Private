"""V70 evidence-grounded reasoning ledger.

This module stores provenance and falsifiable hypotheses. It deliberately does
not alter match probabilities or infer bookmaker intent.
"""
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


KINDS = {"fact", "assumption", "inference", "model_output"}
PHASES = {"pre_match", "lineup", "in_play"}
ROLES = {"supports", "contradicts"}


def _timestamp(value: str, field_name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"{field_name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    kind: str
    statement: str
    source: str
    source_timestamp: str
    observed_at: str
    confidence: float
    reliability: float
    phase: str
    scope: str
    status: str = "verified"

    def validate(self):
        if not self.evidence_id.strip() or not self.statement.strip():
            raise ValueError("evidence_id and statement are required")
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        if self.phase not in PHASES:
            raise ValueError(f"phase must be one of {sorted(PHASES)}")
        if not self.source.strip() or not self.scope.strip():
            raise ValueError("source and scope are required")
        if not 0 <= self.confidence <= 1 or not 0 <= self.reliability <= 1:
            raise ValueError("confidence and reliability must be in [0, 1]")
        _timestamp(self.source_timestamp, "source_timestamp")
        _timestamp(self.observed_at, "observed_at")
        if self.kind == "fact" and self.status != "verified":
            raise ValueError("facts must be marked verified; uncertain reports are not facts")


@dataclass
class Hypothesis:
    hypothesis_id: str
    statement: str
    falsification_criteria: List[str]
    evidence_roles: Dict[str, str] = field(default_factory=dict)
    status: str = "open"
    rationale: str = ""


class ReasoningLedger:
    """Auditable, phase-aware store for evidence and falsifiable hypotheses."""

    def __init__(self, match_id: str, phase: str, cutoff: str):
        if not match_id.strip() or phase not in PHASES:
            raise ValueError("valid match_id and phase are required")
        self.match_id = match_id
        self.phase = phase
        self.cutoff = _timestamp(cutoff, "cutoff")
        self.evidence: Dict[str, Evidence] = {}
        self.hypotheses: Dict[str, Hypothesis] = {}
        self.inferences: List[dict] = []

    def add_evidence(self, evidence: Evidence):
        evidence.validate()
        if evidence.evidence_id in self.evidence:
            raise ValueError("duplicate evidence_id")
        source_time = _timestamp(evidence.source_timestamp, "source_timestamp")
        observed_time = _timestamp(evidence.observed_at, "observed_at")
        if source_time > self.cutoff or observed_time > self.cutoff:
            raise ValueError("evidence after the phase cutoff is prohibited")
        if self.phase == "pre_match" and evidence.phase == "in_play":
            raise ValueError("in-play evidence cannot enter a pre-match ledger")
        if self.phase == "pre_match" and evidence.phase == "lineup":
            raise ValueError("lineup-phase evidence cannot enter a pre-match ledger")
        self.evidence[evidence.evidence_id] = evidence

    def add_hypothesis(self, hypothesis: Hypothesis):
        if not hypothesis.hypothesis_id.strip() or not hypothesis.statement.strip():
            raise ValueError("hypothesis_id and statement are required")
        if not hypothesis.falsification_criteria or any(not x.strip() for x in hypothesis.falsification_criteria):
            raise ValueError("at least one explicit falsification criterion is required")
        if hypothesis.hypothesis_id in self.hypotheses:
            raise ValueError("duplicate hypothesis_id")
        self.hypotheses[hypothesis.hypothesis_id] = hypothesis

    def link_evidence(self, hypothesis_id: str, evidence_id: str, role: str):
        if hypothesis_id not in self.hypotheses:
            raise KeyError("unknown hypothesis")
        if evidence_id not in self.evidence:
            raise KeyError("unknown evidence")
        if role not in ROLES:
            raise ValueError(f"role must be one of {sorted(ROLES)}")
        self.hypotheses[hypothesis_id].evidence_roles[evidence_id] = role

    def evaluate(self, hypothesis_id: str, threshold: float = 0.60):
        if not 0 < threshold <= 1:
            raise ValueError("threshold must be in (0, 1]")
        hypothesis = self.hypotheses[hypothesis_id]
        support, counter = [], []
        for evidence_id, role in hypothesis.evidence_roles.items():
            item = self.evidence[evidence_id]
            strength = item.confidence * item.reliability
            (support if role == "supports" else counter).append(strength)
        support_score = 1.0
        counter_score = 1.0
        # Independent evidence is not assumed; use strongest item and expose
        # both sides rather than summing correlated reports.
        support_score = max(support, default=0.0)
        counter_score = max(counter, default=0.0)
        if support_score >= threshold and counter_score < threshold:
            status = "supported"
        elif counter_score >= threshold and support_score < threshold:
            status = "contradicted"
        elif support_score >= threshold and counter_score >= threshold:
            status = "conflicted"
        else:
            status = "open"
        hypothesis.status = status
        hypothesis.rationale = (
            f"strongest_support={support_score:.3f}; "
            f"strongest_counter={counter_score:.3f}; "
            "correlated evidence is not summed"
        )
        return {"hypothesis_id": hypothesis_id, "status": status,
                "support_score": support_score, "counter_score": counter_score,
                "rationale": hypothesis.rationale}

    def record_inference(self, inference_id: str, conclusion: str,
                         premise_evidence_ids: List[str], rule: str,
                         uncertainty: float, recorded_at: str):
        if not inference_id.strip() or not conclusion.strip() or not rule.strip():
            raise ValueError("inference_id, conclusion and rule are required")
        if not premise_evidence_ids:
            raise ValueError("at least one premise is required")
        if any(eid not in self.evidence for eid in premise_evidence_ids):
            raise KeyError("all inference premises must exist in this ledger")
        if not 0 <= uncertainty <= 1:
            raise ValueError("uncertainty must be in [0, 1]")
        if _timestamp(recorded_at, "recorded_at") > self.cutoff:
            raise ValueError("inference recorded after cutoff")
        record = {"inference_id": inference_id, "conclusion": conclusion,
                  "premise_evidence_ids": list(premise_evidence_ids),
                  "rule": rule, "uncertainty": uncertainty,
                  "recorded_at": recorded_at}
        self.inferences.append(record)
        return record

    def to_dict(self):
        return {
            "schema_version": "v70",
            "match_id": self.match_id,
            "phase": self.phase,
            "cutoff": self.cutoff.isoformat(),
            "evidence": [asdict(item) for item in self.evidence.values()],
            "hypotheses": [asdict(item) for item in self.hypotheses.values()],
            "inferences": list(self.inferences),
            "probability_mutation": False,
        }

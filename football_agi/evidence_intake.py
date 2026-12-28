"""V77 governed evidence intake with source provenance and rights separation."""
from dataclasses import dataclass
from typing import Iterable, Mapping

from .reasoning import Evidence, _timestamp


@dataclass(frozen=True)
class EvidenceSourcePolicy:
    source_id: str
    authority_tier: str
    reliability_prior: float
    permitted_for_storage: bool
    permitted_for_model_training: bool
    licence_reference: str = ""


def ingest_evidence(items: Iterable[Evidence],
                    source_policies: Mapping[str, EvidenceSourcePolicy],
                    phase: str, cutoff: str) -> dict:
    cutoff_dt = _timestamp(cutoff, "cutoff")
    accepted, quarantined = [], []
    seen = set()
    for item in items:
        reason = None
        try:
            item.validate()
            if item.evidence_id in seen:
                raise ValueError("duplicate evidence_id in batch")
            seen.add(item.evidence_id)
            policy = source_policies.get(item.source)
            if policy is None:
                raise ValueError("source is not registered")
            if policy.source_id != item.source:
                raise ValueError("source policy key must match policy source_id")
            if not policy.authority_tier.strip():
                raise ValueError("source authority tier is required")
            if not policy.permitted_for_storage:
                raise PermissionError("source is not cleared for storage")
            if not 0 <= policy.reliability_prior <= 1:
                raise ValueError("invalid source reliability prior")
            if item.phase != phase and not (phase == "lineup" and item.phase == "pre_match"):
                raise ValueError("evidence phase is incompatible with intake phase")
            if _timestamp(item.source_timestamp, "source_timestamp") > cutoff_dt:
                raise ValueError("source timestamp exceeds cutoff")
            if _timestamp(item.observed_at, "observed_at") > cutoff_dt:
                raise ValueError("observation timestamp exceeds cutoff")
            if phase == "pre_match" and item.phase != "pre_match":
                raise ValueError("pre-match intake cannot contain later-phase evidence")
            accepted.append({
                "evidence": item,
                "authority_tier": policy.authority_tier,
                "source_reliability_prior": policy.reliability_prior,
                "model_training_eligible": policy.permitted_for_model_training,
                "licence_reference": policy.licence_reference,
            })
        except (ValueError, PermissionError) as exc:
            reason = str(exc)
            quarantined.append({"evidence_id": getattr(item, "evidence_id", None),
                                "reason": reason})
    return {"accepted": accepted, "quarantined": quarantined,
            "accepted_count": len(accepted), "quarantined_count": len(quarantined),
            "training_eligible_count": sum(x["model_training_eligible"] for x in accepted)}

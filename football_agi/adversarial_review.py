"""V75 evidence conflict, freshness and abstention gates."""
from datetime import datetime, timezone


def review_decision(evidence, hypotheses, required_evidence_ids=(),
                    now=None, max_age_seconds=None, min_confirmed_sources=1):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    by_id = {item.evidence_id: item for item in evidence}
    missing = [eid for eid in required_evidence_ids if eid not in by_id]
    stale, invalid = [], []
    for item in evidence:
        try:
            observed = datetime.fromisoformat(item.observed_at.replace("Z", "+00:00"))
            if observed.tzinfo is None:
                raise ValueError()
            age = (now - observed.astimezone(timezone.utc)).total_seconds()
            if age < 0:
                invalid.append(item.evidence_id)
            elif max_age_seconds is not None and age > max_age_seconds:
                stale.append(item.evidence_id)
        except (ValueError, TypeError, AttributeError):
            invalid.append(item.evidence_id)
    conflicts = [h.hypothesis_id for h in hypotheses if h.status == "conflicted"]
    unsupported = [h.hypothesis_id for h in hypotheses if h.status == "open"]
    verified_sources = {x.source for x in evidence if x.kind == "fact" and x.status == "verified"}
    reasons = []
    if missing: reasons.append("missing_required_evidence")
    if stale: reasons.append("stale_evidence")
    if invalid: reasons.append("invalid_or_future_timestamps")
    if conflicts: reasons.append("conflicted_hypotheses")
    if len(verified_sources) < min_confirmed_sources: reasons.append("insufficient_independent_sources")
    return {
        "status": "abstain" if reasons else "reviewable",
        "reasons": reasons, "missing_evidence_ids": missing,
        "stale_evidence_ids": stale, "invalid_evidence_ids": invalid,
        "conflicted_hypotheses": conflicts, "open_hypotheses": unsupported,
        "verified_source_count": len(verified_sources),
    }

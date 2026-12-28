"""V74 explicit scenario tree with externally supplied, validated weights."""
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    description: str
    probability: float
    evidence_ids: tuple = ()
    assumptions: tuple = ()


def validate_scenarios(scenarios: List[Scenario], tolerance=1e-6) -> dict:
    if not scenarios:
        return {"valid": False, "reason": "no scenarios", "scenarios": []}
    ids = [s.scenario_id for s in scenarios]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        return {"valid": False, "reason": "scenario IDs must be unique", "scenarios": []}
    if any(not 0 <= s.probability <= 1 for s in scenarios):
        return {"valid": False, "reason": "scenario probabilities out of range", "scenarios": []}
    total = sum(s.probability for s in scenarios)
    if abs(total - 1.0) > tolerance:
        return {"valid": False, "reason": "scenario probabilities must sum to one",
                "probability_sum": total, "scenarios": []}
    return {
        "valid": True, "probability_sum": total,
        "scenarios": [{
            "scenario_id": s.scenario_id, "description": s.description,
            "probability": s.probability, "evidence_ids": list(s.evidence_ids),
            "assumptions": list(s.assumptions),
        } for s in scenarios],
        "weights_origin": "caller_supplied_not_model_estimated",
    }

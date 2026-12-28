"""V76 assemble an auditable decision report without changing model probabilities."""


def build_decision_report(match_id, phase, probabilities_1x2, reasoning_ledger,
                          tactical=None, squad=None, market=None, scenarios=None,
                          adversarial=None, model_version="unknown"):
    if phase not in {"pre_match", "lineup", "in_play"}:
        raise ValueError("invalid phase")
    if len(probabilities_1x2) != 3 or any(p < 0 or p > 1 for p in probabilities_1x2):
        raise ValueError("three probabilities in [0, 1] are required")
    if abs(sum(probabilities_1x2) - 1.0) > 1e-8:
        raise ValueError("1X2 probabilities must sum to one")
    if reasoning_ledger.get("match_id") != match_id or reasoning_ledger.get("phase") != phase:
        raise ValueError("reasoning ledger match and phase must match report")
    gate = adversarial or {"status": "abstain", "reasons": ["adversarial_review_not_run"]}
    return {
        "schema_version": "v76",
        "match_id": match_id, "phase": phase, "model_version": model_version,
        "probabilities_1x2": list(probabilities_1x2),
        "probability_source": "statistical_model_input_unchanged",
        "reasoning": reasoning_ledger,
        "tactical_assessment": tactical or [],
        "squad_context": squad or {},
        "market_observations": market or [],
        "scenario_analysis": scenarios or {"valid": False, "reason": "not_provided"},
        "adversarial_review": gate,
        "decision_status": "abstain" if gate.get("status") == "abstain" else "reviewable",
        "limitations": [
            "reasoning outputs do not overwrite calibrated statistical probabilities",
            "unverified claims remain unverified",
            "reviewable is not a recommendation to place a bet",
        ],
    }

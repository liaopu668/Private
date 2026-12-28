"""V71 evidence-backed tactical matchup reasoning; no free-form fact invention."""
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class TacticalSignal:
    signal_id: str
    team: str
    dimension: str
    value: str
    evidence_ids: tuple


@dataclass(frozen=True)
class TacticalMatchup:
    matchup_id: str
    attacking_team: str
    defending_team: str
    attacking_strength: str
    defensive_vulnerability: str
    evidence_ids: tuple
    falsification_criteria: tuple


def assess_tactical_matchups(signals: List[TacticalSignal],
                             ledger_evidence: Dict[str, object]) -> List[dict]:
    """Pair explicit strength/vulnerability signals only when both are sourced."""
    result = []
    for attack in signals:
        if attack.dimension != "attacking_strength":
            continue
        for defence in signals:
            if defence.dimension != "defensive_vulnerability":
                continue
            if attack.team == defence.team or attack.value != defence.value:
                continue
            ids = tuple(dict.fromkeys(attack.evidence_ids + defence.evidence_ids))
            if not ids or any(eid not in ledger_evidence for eid in ids):
                continue
            result.append({
                "attacking_team": attack.team,
                "defending_team": defence.team,
                "matched_dimension": attack.value,
                "evidence_ids": list(ids),
                "status": "candidate_matchup",
                "falsification_required": True,
                "probability_effect": None,
            })
    return result

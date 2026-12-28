"""V72 lineup and motivation evidence classification."""
from dataclasses import dataclass
from typing import Dict, List


VALID_STATUSES = {"confirmed", "reported", "rumoured", "unknown"}
VALID_SIGNAL_TYPES = {"availability", "role_change", "rest_risk", "schedule_pressure",
                      "table_objective", "coach_statement", "rotation_pattern"}


@dataclass(frozen=True)
class SquadSignal:
    signal_id: str
    team: str
    subject: str
    signal_type: str
    status: str
    evidence_ids: tuple
    impact_direction: str = "unknown"


def assess_squad_context(signals: List[SquadSignal],
                         evidence: Dict[str, object]) -> dict:
    accepted, excluded = [], []
    for item in signals:
        valid = (item.status in VALID_STATUSES and item.signal_type in VALID_SIGNAL_TYPES
                 and item.team.strip() and item.subject.strip()
                 and item.evidence_ids
                 and all(eid in evidence for eid in item.evidence_ids))
        record = {
            "signal_id": item.signal_id, "team": item.team,
            "subject": item.subject, "signal_type": item.signal_type,
            "status": item.status, "impact_direction": item.impact_direction,
            "evidence_ids": list(item.evidence_ids),
            "probability_effect": None,
        }
        if valid and item.status != "unknown":
            accepted.append(record)
        else:
            excluded.append(record)
    confirmed = [x for x in accepted if x["status"] == "confirmed"]
    reported = [x for x in accepted if x["status"] in {"reported", "rumoured"}]
    return {
        "confirmed_signals": confirmed,
        "unconfirmed_signals": reported,
        "excluded_or_unknown": excluded,
        "motivation_conclusion": "insufficient_evidence",
        "probability_effect": None,
    }

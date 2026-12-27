"""Core typed records for time-aware football modelling."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class Match:
    match_id: str
    league: str
    kickoff_utc: datetime
    home_team: str
    away_team: str
    home_goals: Optional[int] = None
    away_goals: Optional[int] = None

    def __post_init__(self):
        if self.kickoff_utc.tzinfo is None:
            raise ValueError("kickoff_utc must be timezone-aware")
        if self.home_goals is not None and self.home_goals < 0:
            raise ValueError("home_goals must be non-negative")
        if self.away_goals is not None and self.away_goals < 0:
            raise ValueError("away_goals must be non-negative")


@dataclass(frozen=True)
class OddsSnapshot:
    match_id: str
    captured_at_utc: datetime
    bookmaker: str
    market: str
    selection_odds: tuple[float, ...]
    phase: str = "unknown"

    def __post_init__(self):
        if self.captured_at_utc.tzinfo is None:
            raise ValueError("captured_at_utc must be timezone-aware")
        if not self.selection_odds or any(x <= 1.0 for x in self.selection_odds):
            raise ValueError("decimal odds must all be greater than 1.0")


@dataclass(frozen=True)
class Prediction:
    match_id: str
    predicted_at_utc: datetime
    model_version: str
    probabilities_1x2: tuple[float, float, float]

    def __post_init__(self):
        if self.predicted_at_utc.tzinfo is None:
            raise ValueError("predicted_at_utc must be timezone-aware")
        if len(self.probabilities_1x2) != 3:
            raise ValueError("1X2 prediction must contain three probabilities")
        if any(p < 0 or p > 1 for p in self.probabilities_1x2):
            raise ValueError("probabilities must be in [0, 1]")
        if abs(sum(self.probabilities_1x2) - 1.0) > 1e-8:
            raise ValueError("1X2 probabilities must sum to 1")

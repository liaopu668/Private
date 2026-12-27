from datetime import datetime, timezone, timedelta
import pytest
from football_agi.data_io import latest_pre_kickoff_snapshot
from football_agi.team_strength import estimate_team_strength, expected_goal_rates
from football_agi.ensemble import blend_probabilities
from football_agi.simulation import simulate_scorelines
from football_agi.poisson_dc import score_matrix
from football_agi.lineup_features import summarize_lineup


def test_pre_kickoff_snapshot_excludes_future():
    kickoff = datetime(2026, 1, 2, tzinfo=timezone.utc)
    snaps = [
        {"captured_at_utc": kickoff - timedelta(hours=2), "market": "1x2"},
        {"captured_at_utc": kickoff + timedelta(minutes=1), "market": "1x2"},
    ]
    assert latest_pre_kickoff_snapshot(snaps, kickoff) == snaps[0]


def test_team_strength_uses_only_prior_matches():
    now = datetime(2026, 2, 1, tzinfo=timezone.utc)
    rows = [{"kickoff_utc": now - timedelta(days=10), "home_team": "A", "away_team": "B",
             "home_goals": 2, "away_goals": 0},
            {"kickoff_utc": now + timedelta(days=1), "home_team": "A", "away_team": "C",
             "home_goals": 5, "away_goals": 0}]
    ratings = estimate_team_strength(rows, now)
    assert "C" not in ratings
    assert expected_goal_rates("A", "B", ratings)[0] > 0


def test_ensemble_and_simulation():
    p = blend_probabilities((0.5, 0.3, 0.2), (0.4, 0.35, 0.25), 0.6)
    assert sum(p) == pytest.approx(1.0)
    result = simulate_scorelines(score_matrix(1.3, 1.0), n=2000, seed=7)
    assert result["n"] == 2000
    assert sum((result["home_win"], result["draw"], result["away_win"])) == pytest.approx(1.0)


def test_lineup_time_gate():
    kickoff = datetime(2026, 3, 1, tzinfo=timezone.utc)
    snap = {"published_at_utc": kickoff, "team": "A", "players": [], "absent": []}
    with pytest.raises(ValueError):
        summarize_lineup(snap, kickoff, "A")

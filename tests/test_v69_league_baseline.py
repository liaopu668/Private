from datetime import date

import pytest

from football_agi.league_baseline import fit_league_baseline, predict_expected_goals


def _matches():
    rows = []
    for i in range(30):
        rows.append({
            "match_date": date(2025, 1, 1 + (i % 28)).isoformat(),
            "league": "L1",
            "home_team": "A" if i % 2 == 0 else "B",
            "away_team": "B" if i % 2 == 0 else "A",
            "home_goals": 2 if i % 3 else 1,
            "away_goals": 0 if i % 2 else 1,
            "status": "finished",
        })
    return rows


def test_fit_and_predict_positive_lambdas():
    model = fit_league_baseline(_matches(), as_of_date="2025-02-01")
    home, away = predict_expected_goals(model, "L1", "A", "B")
    assert home > 0 and away > 0
    assert model["target_metric"] == "regulation_time_goals_not_xg"


def test_cutoff_excludes_same_day_and_future_matches():
    rows = _matches()
    rows.append({**rows[0], "match_date": "2025-02-01", "home_goals": 99})
    model = fit_league_baseline(rows, as_of_date="2025-02-01")
    assert model["training_matches"] == 30
    assert model["as_of_date_exclusive"] == "2025-02-01"


def test_unknown_team_uses_neutral_shrunk_rating():
    model = fit_league_baseline(_matches(), as_of_date="2025-02-01")
    home, away = predict_expected_goals(model, "L1", "new club", "A")
    assert home > 0 and away > 0


def test_unknown_league_rejected():
    model = fit_league_baseline(_matches(), as_of_date="2025-02-01")
    with pytest.raises(KeyError):
        predict_expected_goals(model, "L2", "A", "B")


def test_invalid_prior_rejected():
    with pytest.raises(ValueError):
        fit_league_baseline(_matches(), prior_strength=0)

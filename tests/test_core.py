from datetime import datetime, timezone, timedelta
import pytest
from football_agi.odds_normalizer import normalize_decimal_odds
from football_agi.poisson_dc import score_matrix, summarize_1x2, top_scores
from football_agi.metrics import log_loss, multiclass_brier
from football_agi.backtest import walk_forward
from football_agi.calibration import temperature_scale


def test_odds_normalization():
    result = normalize_decimal_odds([2.0, 3.5, 4.0])
    assert sum(result["probabilities"]) == pytest.approx(1.0)
    assert result["overround"] > 0


def test_score_matrix_and_1x2():
    matrix = score_matrix(1.4, 1.1, max_goals=8, rho=-0.05)
    assert sum(map(sum, matrix)) == pytest.approx(1.0)
    assert sum(summarize_1x2(matrix)) == pytest.approx(1.0)
    assert len(top_scores(matrix, 3)) == 3


def test_metrics():
    p = [[0.7, 0.2, 0.1], [0.1, 0.3, 0.6]]
    assert log_loss(p, [0, 2]) > 0
    assert multiclass_brier(p, [0, 2]) >= 0


def test_temperature():
    p = temperature_scale([0.7, 0.2, 0.1], 1.5)
    assert sum(p) == pytest.approx(1.0)


def test_walk_forward_no_target_label_in_callback():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [{"kickoff_utc": start + timedelta(days=i), "features": {"x": i}, "actual": i % 3} for i in range(6)]
    def predictor(history, features):
        assert all("actual" in row for row in history)
        assert "actual" not in features
        return (0.34, 0.33, 0.33)
    result = walk_forward(rows, 3, predictor)
    assert result["n"] == 3

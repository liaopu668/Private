from football_agi.temporal_split import chronological_date_split
from football_agi.poisson_fit import fit_poisson_model, predict_goal_rates


def test_temporal_split_keeps_same_date_together():
    rows = [{"match_date": f"2026-01-{day:02d}", "id": i}
            for i, day in enumerate([1, 1, 2, 3, 4, 5, 6, 7, 8, 9])]
    split = chronological_date_split(rows, 0.6, 0.2)
    sets = [set(r["match_date"] for r in split[k])
            for k in ("train", "validation", "test")]
    assert not (sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2])
    assert sum(map(len, (split["train"], split["validation"], split["test"]))) == len(rows)


def test_poisson_fit_returns_finite_rates():
    rows = []
    teams = ["A", "B", "C", "D"]
    for i in range(48):
        home, away = teams[i % 4], teams[(i + 1) % 4]
        if home == away:
            away = teams[(i + 2) % 4]
        rows.append({"home_team": home, "away_team": away,
                     "home_goals": (i * 3) % 4, "away_goals": (i * 2) % 3,
                     "status": "finished"})
    model = fit_poisson_model(rows, maxiter=300)
    h, a = predict_goal_rates(model, "A", "B")
    assert model["training_matches"] == 48
    assert h > 0 and a > 0
    assert model["optimizer_success"]

def test_normalized_loader_keeps_date_only_kickoff_blank(tmp_path):
    from football_agi.data_io import load_normalized_matches_csv
    path = tmp_path / "matches.csv"
    path.write_text(
        "match_id,league_code,match_date,home_team,away_team,home_goals,away_goals,status,kickoff_utc,kickoff_time_known\\n"
        "m1,ENG1,2025-08-10,A,B,2,1,finished,,false\\n",
        encoding="utf-8")
    rows = load_normalized_matches_csv(path)
    assert rows[0]["match_date"] == "2025-08-10"
    assert rows[0]["kickoff_utc"] is None


def test_dixon_coles_fit_estimates_rho_and_rates():
    from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
    rows = []
    teams = ["A", "B", "C", "D", "E"]
    for i in range(120):
        home = teams[i % len(teams)]
        away = teams[(i * 2 + 1) % len(teams)]
        if home == away:
            away = teams[(i + 2) % len(teams)]
        rows.append({
            "match_date": f"2025-{1 + i // 30:02d}-{1 + i % 28:02d}",
            "home_team": home, "away_team": away,
            "home_goals": (i * 7 + i // 3) % 5,
            "away_goals": (i * 3 + i // 7) % 4,
            "status": "finished",
        })
    model = fit_dixon_coles_model(rows, maxiter=1200)
    home_rate, away_rate = predict_goal_rates(model, "A", "B")
    assert model["model"] == "time_decayed_dixon_coles_v1"
    assert model["decay_rate_per_day"] == 0.003
    assert -0.15 <= model["rho"] <= 0.15
    assert home_rate > 0 and away_rate > 0


def test_validation_temperature_and_blend_fit():
    from football_agi.calibration import fit_temperature
    from football_agi.ensemble import fit_model_market_weight
    model = [[0.7, 0.2, 0.1], [0.1, 0.7, 0.2]] * 15
    market = [[0.5, 0.3, 0.2], [0.2, 0.5, 0.3]] * 15
    actual = [0, 1] * 15
    fitted = fit_temperature(model, actual)
    blended = fit_model_market_weight(model, market, actual)
    assert fitted["temperature"] > 0
    assert 0.0 <= blended["model_weight"] <= 1.0
    assert fitted["validation_samples"] == 30


def test_extra_metrics():
    from football_agi.metrics import expected_calibration_error, scoreline_topk_accuracy
    assert 0 <= expected_calibration_error([[0.8, 0.1, 0.1]], [0]) <= 1
    assert scoreline_topk_accuracy([[[0.5, 0.2], [0.2, 0.1]]], [(0, 0)], k=1) == 1.0


def test_time_decay_weights_are_monotonic_and_same_day_equal():
    from football_agi.poisson_fit import exponential_time_weights
    rows = [{"match_date": "2026-01-01"}, {"match_date": "2026-01-01"},
            {"match_date": "2026-01-11"}, {"match_date": "2026-02-01"}]
    weights = exponential_time_weights(rows, reference_date="2026-02-01",
                                       decay_rate_per_day=0.01)
    assert weights[0] == weights[1]
    assert weights[0] < weights[2] < weights[3]
    assert abs(sum(weights) - len(rows)) < 1e-10


def test_rolling_origin_is_strictly_chronological_and_keeps_same_day():
    from football_agi.temporal_split import rolling_origin_splits
    rows = [{"match_date": f"2026-01-{day:02d}", "id": day}
            for day in range(1, 32)]
    rows.extend([{"match_date": "2026-01-15", "id": 100}])
    folds = rolling_origin_splits(rows, ["2026-01-15", "2026-01-25"],
                                  test_window_days=5, min_train_matches=10)
    assert len(folds) == 2
    first = folds[0]
    assert max(r["match_date"] for r in first["train"]) < first["boundaries"]["test_start"]
    same_day = [r for r in first["test"] if r["match_date"] == "2026-01-15"]
    assert {r["id"] for r in same_day} == {15, 100}
    assert not set(r["id"] for r in first["train"]) & set(r["id"] for r in first["test"])


def test_time_decayed_dc_records_reference_and_effective_sample():
    from football_agi.poisson_fit import fit_dixon_coles_model
    rows = []
    teams = ["A", "B", "C", "D", "E"]
    for i in range(120):
        home, away = teams[i % 5], teams[(i * 2 + 1) % 5]
        if home == away:
            away = teams[(i + 2) % 5]
        rows.append({"match_date": f"2025-{1 + i // 30:02d}-{1 + i % 28:02d}",
                     "home_team": home, "away_team": away,
                     "home_goals": (i * 7 + i // 3) % 5,
                     "away_goals": (i * 3 + i // 7) % 4,
                     "status": "finished"})
    model = fit_dixon_coles_model(rows, maxiter=1500,
                                  reference_date="2025-05-01")
    assert model["model"] == "time_decayed_dixon_coles_v1"
    assert model["reference_date"] == "2025-05-01"
    assert 0 < model["effective_sample_size"] <= 120

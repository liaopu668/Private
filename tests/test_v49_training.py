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

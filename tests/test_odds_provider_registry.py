import json
from pathlib import Path


def test_odds_api_rights_and_coverage_are_recorded_with_constraints():
    root = Path(__file__).resolve().parents[1]
    registry = json.loads((root / "data" / "odds_provider_registry.json").read_text(encoding="utf-8"))
    provider = next(x for x in registry["providers"] if x["id"] == "the_odds_api_v4")
    assert provider["allowed_for_model_training"] is True
    assert provider["permitted_for_storage"] is True
    assert provider["raw_data_redistribution_permitted"] is False
    assert provider["free_tier"]["advertised_credits_per_month"] == 500
    assert provider["free_tier"]["historical_odds"] is False
    assert provider["crown_bookmaker_listed"] is False
    assert set(provider["candidate_sport_keys"]) == {
        "ENG1", "GER1", "ESP1", "ITA1", "FRA1", "UEFA_CL"
    }

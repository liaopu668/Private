from datetime import datetime, timezone

from football_agi.reasoning import Evidence, Hypothesis, ReasoningLedger
from football_agi.tactical_reasoning import TacticalSignal, assess_tactical_matchups
from football_agi.lineup_reasoning import SquadSignal, assess_squad_context
from football_agi.market_reasoning import compare_market_quotes
from football_agi.scenario_reasoning import Scenario, validate_scenarios
from football_agi.adversarial_review import review_decision
from football_agi.decision_report import build_decision_report


T = "2026-12-28T00:00:00Z"


def ev(eid="e1", source="club", kind="fact", status="verified"):
    return Evidence(eid, kind, "sourced observation", source, T, T, .9, .9,
                    "pre_match", "match:1", status)


def ledger():
    x = ReasoningLedger("m1", "pre_match", "2026-12-28T01:00:00Z")
    x.add_evidence(ev())
    return x


def test_v71_only_pairs_matching_sourced_dimensions():
    signals = [
        TacticalSignal("a", "Home", "attacking_strength", "wide_transition", ("e1",)),
        TacticalSignal("d", "Away", "defensive_vulnerability", "wide_transition", ("e1",)),
        TacticalSignal("bad", "Away2", "defensive_vulnerability", "press", ("missing",)),
    ]
    result = assess_tactical_matchups(signals, {"e1": ev()})
    assert len(result) == 1 and result[0]["probability_effect"] is None


def test_v72_separates_confirmed_reported_and_unknown():
    signals = [
        SquadSignal("s1", "Home", "Player A", "availability", "confirmed", ("e1",)),
        SquadSignal("s2", "Away", "Player B", "availability", "rumoured", ("e1",)),
        SquadSignal("s3", "Home", "Motivation", "table_objective", "unknown", ()),
    ]
    out = assess_squad_context(signals, {"e1": ev()})
    assert len(out["confirmed_signals"]) == 1
    assert len(out["unconfirmed_signals"]) == 1
    assert out["motivation_conclusion"] == "insufficient_evidence"


def test_v73_market_change_is_descriptive_and_pre_match_only():
    quotes = [
        {"bookmaker":"A","selection":"H","odds":2.0,"captured_at_epoch":1,"phase":"pre_match"},
        {"bookmaker":"A","selection":"H","odds":1.8,"captured_at_epoch":2,"phase":"pre_match"},
        {"bookmaker":"A","selection":"H","odds":1.5,"captured_at_epoch":3,"phase":"in_play"},
    ]
    out = compare_market_quotes(quotes)
    assert out[0]["direction"] == "shortening"
    assert out[0]["cause"] == "undetermined"
    assert out[0]["bookmaker_intent_inferred"] is False
    assert out[0]["latest_observed_odds"] == 1.8


def test_v74_scenario_weights_must_sum_to_one():
    assert validate_scenarios([Scenario("a","A",.6), Scenario("b","B",.4)])["valid"]
    assert not validate_scenarios([Scenario("a","A",.6), Scenario("b","B",.3)])["valid"]


def test_v75_abstains_on_conflict_and_stale_data():
    x = ledger()
    h = Hypothesis("h", "Claim", ["clear disproof"], status="conflicted")
    now = datetime(2026, 12, 28, 2, tzinfo=timezone.utc)
    out = review_decision([ev()], [h], now=now, max_age_seconds=60)
    assert out["status"] == "abstain"
    assert "conflicted_hypotheses" in out["reasons"]
    assert "stale_evidence" in out["reasons"]


def test_v76_report_does_not_change_probabilities_and_defaults_to_abstain():
    x = ledger()
    report = build_decision_report("m1", "pre_match", (.5,.25,.25), x.to_dict())
    assert report["probabilities_1x2"] == [.5,.25,.25]
    assert report["decision_status"] == "abstain"
    assert report["probability_source"] == "statistical_model_input_unchanged"

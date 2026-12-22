import logging

import pytest

from backend.arena.hand_log import HandLogFormatter
from backend.arena.match import Match, MatchConfig
from backend.bots.base import Bot, Decision
from backend.bots.random_bot import RandomBot
from backend.bots.rule_bot import RuleBot
from backend.cli import main
from backend.engine.actions import ActionType
from backend.engine.events import (
    ActionCorrected,
    BotReasoning,
    DecisionInsight,
    Event,
    HoleCardsDealt,
    PlayerActed,
    PlayerToAct,
    StreetEquities,
    TableTalk,
)
from backend.engine.observation import PlayerObservation


class CrashingBot(Bot):
    def decide(self, observation: PlayerObservation) -> Decision:
        raise RuntimeError("boom")


class AlwaysRaiseHugeBot(Bot):
    """Asks for absurd raises, including when raising isn't allowed."""

    def decide(self, observation: PlayerObservation) -> Decision:
        return Decision(ActionType.RAISE, 10**9, reasoning="max pressure", table_talk="All in!")


class SpyBot(RandomBot):
    """Records every event it is shown."""

    def __init__(self, name: str, seed: int) -> None:
        super().__init__(name, seed=seed)
        self.seen: list[Event] = []
        self.seat: int | None = None

    def decide(self, observation: PlayerObservation) -> Decision:
        self.seat = observation.seat
        return super().decide(observation)

    def observe(self, event: Event) -> None:
        self.seen.append(event)


def test_match_conserves_chips_and_reports_results() -> None:
    bots: list[Bot] = [RuleBot("Rule"), RandomBot("Rand", seed=1), RandomBot("Rand2", seed=2)]
    result = Match(bots, MatchConfig(seed=5)).run(300)
    assert result.hands_played == 300
    assert sum(p.net_chips for p in result.players) == 0
    assert all(p.errors == 0 and p.corrections == 0 for p in result.players)


def test_freezeout_stops_when_one_player_has_all_chips() -> None:
    bots: list[Bot] = [AlwaysRaiseHugeBot("Shover"), AlwaysRaiseHugeBot("Shover2")]
    result = Match(bots, MatchConfig(starting_stack=1000, reset_stacks=False)).run(1000)
    assert result.hands_played < 1000
    assert sorted(result.final_stacks) == [0, 2000]


def test_crashing_bot_falls_back_to_check_or_fold(caplog: pytest.LogCaptureFixture) -> None:
    events: list[Event] = []
    bots: list[Bot] = [CrashingBot("Crash"), RuleBot("Rule")]
    with caplog.at_level(logging.ERROR):
        result = Match(bots, MatchConfig(seed=1), listeners=[events.append]).run(20)
    assert result.hands_played == 20
    assert result.players[0].errors > 0
    assert "Crash failed to decide" in caplog.text
    assert any(isinstance(e, BotReasoning) and "bot error" in e.text for e in events)


def test_illegal_actions_are_corrected_logged_and_published(
    caplog: pytest.LogCaptureFixture,
) -> None:
    events: list[Event] = []
    bots: list[Bot] = [AlwaysRaiseHugeBot("Shover"), RuleBot("Rule"), RuleBot("Rule2")]
    with caplog.at_level(logging.WARNING):
        result = Match(bots, MatchConfig(seed=2), listeners=[events.append]).run(30)
    corrections = [e for e in events if isinstance(e, ActionCorrected)]
    assert corrections
    assert result.players[0].corrections == len(corrections)
    assert "corrected" in caplog.text
    assert any(isinstance(e, TableTalk) and e.text == "All in!" for e in events)


def test_bots_only_see_their_own_hole_cards_and_reasoning() -> None:
    spies = [SpyBot(f"Spy{i}", seed=i) for i in range(3)]
    Match(list(spies), MatchConfig(seed=3)).run(50)
    for seat, spy in enumerate(spies):
        for event in spy.seen:
            if isinstance(event, HoleCardsDealt | BotReasoning):
                assert event.seat == seat


def test_decision_insight_from_monte_carlo() -> None:
    from backend.bots.monte_carlo_bot import MonteCarloBot

    events: list[Event] = []
    Match(
        [
            MonteCarloBot("MC", iterations=200, seed=1),
            RuleBot("Rule"),
        ],
        MatchConfig(seed=4, starting_stack=800),
        listeners=[events.append],
    ).run(3)
    insights = [e for e in events if isinstance(e, DecisionInsight)]
    assert insights
    assert any(e.equity is not None and e.pot_odds is not None for e in insights)
    assert all(e.tag for e in insights)


def test_cfr_insight_includes_confidence() -> None:
    from backend.bots.registry import create_bot

    events: list[Event] = []
    Match(
        [create_bot("professor", "Fox", seed=1), RuleBot("Eagle")],
        MatchConfig(seed=8, starting_stack=400),
        listeners=[events.append],
    ).run(2)
    cfr = [e for e in events if isinstance(e, DecisionInsight) and e.tag == "cfr"]
    assert cfr
    assert any(e.confidence is not None and 0 <= e.confidence <= 1 for e in cfr)
    assert any(e.training_iterations and e.training_iterations >= 2000 for e in cfr)


def test_street_equities_overlay_when_enabled() -> None:
    events: list[Event] = []
    Match(
        [RuleBot("A"), RuleBot("B")],
        MatchConfig(seed=21, starting_stack=600, equity_samples=80),
        listeners=[events.append],
    ).run(2)
    snaps = [e for e in events if isinstance(e, StreetEquities)]
    assert snaps
    first = snaps[0]
    assert len(first.seats) >= 2
    assert len(first.equities) == len(first.seats)
    assert sum(first.equities) == pytest.approx(1.0, abs=0.02)
    assert all(0.0 <= x <= 1.0 for x in first.equities)


def test_player_to_act_emitted_before_each_decision() -> None:
    events: list[Event] = []
    Match(
        [RuleBot("A"), RuleBot("B")],
        MatchConfig(seed=11, starting_stack=500),
        listeners=[events.append],
    ).run(5)
    to_act = [e for e in events if isinstance(e, PlayerToAct)]
    acted = [e for e in events if isinstance(e, PlayerActed)]
    assert to_act
    assert len(to_act) == len(acted)
    # Each cue names the seat that then acts.
    assert [e.seat for e in to_act] == [e.seat for e in acted]


def test_matches_are_deterministic() -> None:
    def run() -> list[Event]:
        events: list[Event] = []
        bots: list[Bot] = [RuleBot("A"), RandomBot("B", seed=4), RandomBot("C", seed=5)]
        Match(bots, MatchConfig(seed=9), listeners=[events.append]).run(100)
        return events

    assert run() == run()


def test_hand_log_formats_every_event() -> None:
    formatter = HandLogFormatter()
    lines: list[str] = []

    def collect(event: Event) -> None:
        line = formatter.format(event)
        if line is not None:
            lines.append(line)

    bots: list[Bot] = [RuleBot("A"), RandomBot("B", seed=4)]
    Match(bots, MatchConfig(seed=1), listeners=[collect]).run(20)
    text = "\n".join(lines)
    assert "=== Hand #1" in text
    assert "posts small blind" in text
    assert "thinks:" in text


def test_cli_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--hands", "20", "--bots", "rule,random,rule", "--seed", "1"]) == 0
    out = capsys.readouterr().out
    assert "20 hands" in out
    assert "bb/100" in out


def test_cli_rejects_bad_arguments() -> None:
    with pytest.raises(SystemExit):
        main(["--bots", "rule"])
    with pytest.raises(SystemExit):
        main(["--blinds", "fifty"])


def _fox_insights(kind: str) -> list[DecisionInsight]:
    from backend.bots.registry import create_bot

    events: list[Event] = []
    Match(
        [create_bot(kind, "Fox", seed=1), RuleBot("Eagle")],
        MatchConfig(seed=8, starting_stack=400),
        listeners=[events.append],
    ).run(40)
    return [e for e in events if isinstance(e, DecisionInsight) and e.seat == 0]


def test_fox_publishes_what_it_has_learned_about_the_opponent() -> None:
    reads = [e for e in _fox_insights("professor") if e.read_fold is not None]
    assert reads, "after 40 hands Fox should have a read to show"
    for e in reads:
        assert e.read_who == "Eagle"
        assert 0 <= (e.read_fold or 0) <= 1
        assert 0 <= (e.read_aggr or 0) <= 1
        assert 0 < (e.read_confidence or 0) <= 1
    # Blueprint decisions also carry the mix from before the read bent it.
    bent = [e for e in reads if e.tag == "cfr"]
    assert bent
    assert all(sum(p for _, p in e.base_mix) == pytest.approx(1.0, abs=1e-3) for e in bent)


def test_static_fox_publishes_no_reads() -> None:
    assert all(e.read_fold is None for e in _fox_insights("professor_static"))

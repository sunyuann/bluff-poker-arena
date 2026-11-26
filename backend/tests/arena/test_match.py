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
    Event,
    HoleCardsDealt,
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

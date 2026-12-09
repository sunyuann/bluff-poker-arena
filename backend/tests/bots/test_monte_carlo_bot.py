"""Tests for the equity-vs-pot-odds MonteCarloBot."""

from __future__ import annotations

from backend.bots.base import Bot
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.bots.random_bot import RandomBot
from backend.bots.registry import create_bot
from backend.engine.actions import ActionType
from backend.tests.bots.test_bots import observe_first_decision, play_random_hands


def test_calls_when_equity_covers_pot_odds() -> None:
    # Pocket aces facing a modest raise: equity ~85%, pot odds are much lower.
    # Seat 0 (UTG) raises with trash; seat 1 (SB) holds the aces.
    obs = observe_first_decision(["7c 2d", "As Ad", "8h 3s"], "", "0: raise 300")
    # Seat 1 faces a raise to 300 with 50 already in: call 250 into pot 450 -> odds ~36%.
    assert obs.seat == 1
    assert obs.pot_odds < 0.4
    decision = MonteCarloBot(iterations=3_000, raise_equity=0.95, seed=1).decide(obs)
    assert decision.action is ActionType.CALL
    assert "equity" in decision.reasoning
    assert "pot odds" in decision.reasoning
    assert "-> call" in decision.reasoning


def test_folds_trash_when_pot_odds_are_bad() -> None:
    # 72o facing a raise: equity ~35% vs one random hand, worse multiway, pot odds high.
    obs = observe_first_decision(["As Kd", "7c 2d", "8h 3s"], "", "0: raise 800")
    assert obs.seat == 1
    decision = MonteCarloBot(iterations=3_000, seed=2).decide(obs)
    assert decision.action is ActionType.FOLD
    assert "-> fold" in decision.reasoning


def test_raises_strong_hands_for_value() -> None:
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"])
    decision = MonteCarloBot(iterations=3_000, raise_equity=0.55, seed=3).decide(obs)
    assert decision.action is ActionType.RAISE
    assert "raise" in decision.reasoning


def test_checks_when_check_is_free_and_not_raising() -> None:
    # Weak hand, limped to the big blind: equity is low enough not to raise.
    obs = observe_first_decision(["As Kd", "Qc Jd", "7c 2d"], "", "0: call", "1: call")
    assert obs.legal.can_check
    decision = MonteCarloBot(iterations=2_000, raise_equity=0.90, seed=4).decide(obs)
    assert decision.action is ActionType.CHECK
    assert "-> check" in decision.reasoning


def test_reasoning_mentions_board_postflop() -> None:
    obs = observe_first_decision(
        ["As Ad", "Kc Qd", "7h 2s"],
        "Ah 9c 4d",
        "0: call",
        "1: call",
        "2: check",
    )
    decision = MonteCarloBot(iterations=2_000, seed=5).decide(obs)
    assert "on [" in decision.reasoning
    assert "Ah" in decision.reasoning or "equity" in decision.reasoning


def test_seeded_bot_is_reproducible() -> None:
    obs = observe_first_decision(["Kc Qc", "7c 2d", "8h 3s"])
    a = MonteCarloBot(iterations=1_000, seed=9)
    b = MonteCarloBot(iterations=1_000, seed=9)
    assert [a.decide(obs) for _ in range(5)] == [b.decide(obs) for _ in range(5)]


def test_only_chooses_legal_actions() -> None:
    bots: list[Bot] = [
        MonteCarloBot("MC1", iterations=400, seed=1),
        RandomBot("R", seed=2),
        MonteCarloBot("MC2", iterations=400, seed=3),
    ]
    play_random_hands(bots, hands=40, seed=11)


def test_registry() -> None:
    bot = create_bot("montecarlo", "MC", seed=7)
    assert isinstance(bot, MonteCarloBot)
    assert bot.seed == 7

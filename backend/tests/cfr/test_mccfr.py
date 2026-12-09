"""Smoke tests for abstract Hold'em MCCFR and the CFR bot mapping."""

from __future__ import annotations

from pathlib import Path

from backend.arena.match import Match, MatchConfig
from backend.bots.base import Bot
from backend.bots.cfr_bot import CFRBot
from backend.bots.rule_bot import RuleBot
from backend.cfr.abstraction import ALL_IN, CHECK_CALL, HALF_POT, abstract_to_raise_to
from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
from backend.cfr.mccfr import ExternalSamplingMCCFR
from backend.cfr.trainer import InfoSetStats, StrategyStore
from backend.engine.actions import ActionType
from backend.tests.bots.test_bots import observe_first_decision


def test_mccfr_runs_and_grows_infosets(tmp_path: Path) -> None:
    game = AbstractHoldEm(HoldEmConfig(starting_stack=10), seed=1)
    trainer = ExternalSamplingMCCFR(game, seed=1)
    store = trainer.train(50)
    assert store.iterations == 50
    assert len(store.nodes) > 5
    path = tmp_path / "strat.json"
    store.save(path)
    loaded = StrategyStore.load(path)
    assert loaded.iterations == 50
    assert len(loaded.nodes) == len(store.nodes)


def test_abstract_game_terminates() -> None:
    import random

    game = AbstractHoldEm(HoldEmConfig(starting_stack=10), seed=2)
    rng = random.Random(2)
    for _ in range(30):
        state = game.initial_state()
        steps = 0
        while not game.is_terminal(state) and steps < 200:
            if game.current_player(state) < 0:
                state = game.sample_chance(state, rng)
            else:
                actions = game.legal_actions(state)
                assert actions
                state = game.next_state(state, actions[rng.randrange(len(actions))])
            steps += 1
        assert game.is_terminal(state)
        assert abs(sum(game.utility(state, p) for p in (0, 1))) < 1e-9


def test_cfr_bot_maps_strategy_onto_engine_actions() -> None:
    """A hand-built strategy that always half-pots must produce a legal raise."""
    store: StrategyStore[str] = StrategyStore()
    # Catch-all: whatever infoset we hit, prefer half_pot / check_call / fold.
    # We inject nodes on the fly by deciding after peeking the bot's info key.
    bot = CFRBot("Prof", store=store, seed=1)
    bot.bind_seat(0)
    obs = observe_first_decision(["As Ad", "7c 2d"])
    # Seed the store with a node for this exact infoset that always raises half-pot.
    info = bot._info_set(obs)
    store.nodes[info] = InfoSetStats(
        actions=(CHECK_CALL, HALF_POT, ALL_IN),
        regret=[0.0, 10.0, 0.0],
        strategy_sum=[0.0, 100.0, 0.0],
    )
    decision = bot.decide(obs)
    assert decision.action is ActionType.RAISE
    expected = obs.legal.clamp_raise_to(
        abstract_to_raise_to(HALF_POT, street_bet=0, to_call=100, stack=10_000, pot=150)
    )
    assert decision.amount == expected
    assert "CFR" in decision.reasoning


def test_cfr_bot_fallback_multiway() -> None:
    store: StrategyStore[str] = StrategyStore()
    bot = CFRBot("Prof", store=store, seed=2)
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"])
    decision = bot.decide(obs)
    assert "multiway fallback" in decision.reasoning


def test_cfr_bot_plays_a_match(tmp_path: Path) -> None:
    game = AbstractHoldEm(HoldEmConfig(starting_stack=10), seed=3)
    store = ExternalSamplingMCCFR(game, seed=3).train(80)
    path = tmp_path / "p.json"
    store.save(path)
    bots: list[Bot] = [CFRBot("Prof", strategy_path=path, seed=3), RuleBot("Rule")]
    result = Match(bots, MatchConfig(seed=4, starting_stack=1_000)).run(15)
    assert result.hands_played == 15
    assert sum(p.net_chips for p in result.players) == 0

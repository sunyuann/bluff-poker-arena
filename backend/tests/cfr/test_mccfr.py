"""Smoke tests for abstract Hold'em MCCFR and the CFR bot mapping."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.arena.match import Match, MatchConfig
from backend.bots.base import Bot
from backend.bots.cfr_bot import CFRBot, _purified
from backend.bots.rule_bot import RuleBot
from backend.cfr.abstraction import (
    ALL_IN,
    CHECK_CALL,
    FOLD,
    HALF_POT,
    abstract_to_raise_to,
)
from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
from backend.cfr.mccfr import ExternalSamplingMCCFR
from backend.cfr.trainer import InfoSetStats, StrategyStore
from backend.engine.actions import ActionType
from backend.engine.events import BlindPosted, HandStarted, PlayerActed
from backend.engine.observation import Street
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


def test_slim_save_plays_the_same_but_is_smaller_and_not_resumable(tmp_path: Path) -> None:
    store = ExternalSamplingMCCFR(
        AbstractHoldEm(HoldEmConfig(starting_stack=10), seed=3), seed=3
    ).train(80)
    full, slim = tmp_path / "full.json", tmp_path / "slim.json.gz"
    store.save(full)
    store.save(slim, slim=True)
    assert slim.stat().st_size < full.stat().st_size

    loaded = StrategyStore.load(slim)
    assert loaded.iterations == store.iterations
    assert loaded.nodes.keys() == store.nodes.keys()
    for key, node in store.nodes.items():
        got = loaded.nodes[key]
        assert got.actions == node.actions
        assert got.average_strategy() == pytest.approx(node.average_strategy(), abs=1e-2)
        assert got.regret == [0.0] * len(node.actions)  # regrets are dropped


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


def test_cfr_bot_thinks_instead_of_guessing_in_untrained_spots() -> None:
    """An unseen (or barely trained) info set must not be played from a uniform shrug."""
    store: StrategyStore[str] = StrategyStore()
    bot = CFRBot("Prof", store=store, seed=1)
    bot.bind_seat(0)
    obs = observe_first_decision(["7c 2d", "As Ad"])  # junk hand to act first

    decision = bot.decide(obs)
    assert "off-blueprint" in decision.reasoning
    assert store.nodes == {}  # looking something up must not invent a strategy

    # Barely trained (visit mass far below the trust threshold) is treated the same way.
    info = bot._info_set(obs)
    store.nodes[info] = InfoSetStats(
        actions=(CHECK_CALL, ALL_IN), regret=[0.0, 0.0], strategy_sum=[0.5, 0.5]
    )
    assert "off-blueprint" in bot.decide(obs).reasoning


def test_cfr_bot_never_plays_actions_the_blueprint_barely_uses() -> None:
    """A 3% action is training noise; purification removes it instead of sampling it."""
    store: StrategyStore[str] = StrategyStore()
    bot = CFRBot("Prof", store=store, seed=7)
    bot.bind_seat(0)
    obs = observe_first_decision(["As Ad", "7c 2d"])
    info = bot._info_set(obs)
    store.nodes[info] = InfoSetStats(
        actions=(FOLD, CHECK_CALL, ALL_IN),
        regret=[0.0, 0.0, 0.0],
        strategy_sum=[300.0, 670.0, 30.0],
    )
    for _ in range(300):
        decision = bot.decide(obs)
        assert decision.action is not ActionType.RAISE
        assert "CFR" in decision.reasoning


def test_purified_renormalises_and_keeps_flat_strategies() -> None:
    legal = (FOLD, CHECK_CALL, HALF_POT)
    assert _purified((FOLD, CHECK_CALL, HALF_POT), [0.03, 0.57, 0.40], legal) == pytest.approx(
        [0.0, 0.57 / 0.97, 0.40 / 0.97]
    )
    # Many near-equal actions: nothing is "noise", so nothing is dropped.
    flat = [1 / 13] * 13
    many = tuple(f"a{i}" for i in range(13))
    assert _purified(many, flat, many) == pytest.approx(flat)
    # Stored actions that aren't legal now are ignored; no overlap means no answer.
    assert _purified((FOLD, ALL_IN), [0.5, 0.5], (CHECK_CALL, HALF_POT)) is None


def _history_after(*raises: int) -> list[str]:
    """Feed a heads-up hand (blinds 50/100, 10k stacks) and return the bot's action log."""
    store: StrategyStore[str] = StrategyStore()
    bot = CFRBot("Prof", store=store, seed=1)
    bot.observe(
        HandStarted(
            hand_number=1,
            seed=None,
            button=0,
            small_blind_seat=0,
            big_blind_seat=1,
            small_blind=50,
            big_blind=100,
            names=("a", "b"),
            stacks=(10_000, 10_000),
            dealt_in=(0, 1),
        )
    )
    bot.observe(BlindPosted(seat=0, blind="small", amount=50))
    bot.observe(BlindPosted(seat=1, blind="big", amount=100))
    pot, bets = 150, [50, 100]
    for i, raise_to in enumerate(raises):
        seat = i % 2
        added = raise_to - bets[seat]
        pot += added
        bets[seat] = raise_to
        bot.observe(
            PlayerActed(
                seat=seat,
                street=Street.PREFLOP,
                action=ActionType.RAISE,
                added=added,
                street_total=raise_to,
                all_in=raise_to >= 10_000,
                pot=pot,
            )
        )
    return bot._history


def test_cfr_bot_labels_raises_by_size_not_as_all_in() -> None:
    # SB has 50 in, owes 50 more, pot is 150. Half-pot raise = to 50+50+75, pot raise = to 250.
    assert _history_after(175) == ["0:half_pot"]
    assert _history_after(250) == ["0:pot"]
    assert _history_after(10_000) == ["0:all_in"]


def test_cfr_bot_sizes_a_reraise_against_the_raisers_own_chips() -> None:
    # SB pots to 250 (pot now 350). BB (100 in, owes 150) pot-raises to 100+150+350 = 600.
    assert _history_after(250, 600) == ["0:pot", "1:pot"]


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

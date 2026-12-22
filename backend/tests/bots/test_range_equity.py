from __future__ import annotations

import pytest

from backend.bots.cfr_bot import CFRBot
from backend.bots.equity import estimate_equity
from backend.bots.range_equity import range_equity
from backend.cfr.trainer import StrategyStore
from backend.engine.cards import parse_cards
from backend.engine.events import HandStarted
from backend.engine.ranges import COMBOS, NUM_COMBOS
from backend.tests.bots.test_bots import observe_first_decision


def _only(*holes: str) -> list[float]:
    """A range that is exactly the listed two-card hands."""
    wanted = {frozenset(int(c) for c in parse_cards(h)) for h in holes}
    return [1.0 if frozenset((int(a), int(b))) in wanted else 0.0 for a, b in COMBOS]


def test_uniform_range_matches_random_hand_equity() -> None:
    hole = parse_cards("Ah Kd")
    uniform = [1.0] * NUM_COMBOS
    ranged = range_equity(hole, (), [uniform], iterations=4_000, seed=1)
    random_hand = estimate_equity(hole, opponents=1, iterations=4_000, seed=1)
    assert ranged.equity == pytest.approx(random_hand.equity, abs=0.04)


def test_a_strong_range_lowers_equity() -> None:
    hole = parse_cards("Kh Kd")
    vs_uniform = range_equity(hole, (), [[1.0] * NUM_COMBOS], iterations=1_500, seed=2)
    vs_aces = range_equity(hole, (), [_only("As Ac", "Ah Ad")], iterations=600, seed=2)
    assert vs_aces.equity < 0.25 < vs_uniform.equity


def test_equity_is_exact_when_the_range_is_one_hand_on_the_river() -> None:
    hole = parse_cards("As Ks")
    board = parse_cards("Qs Js Ts 2d 3c")  # royal flush
    result = range_equity(hole, board, [_only("7h 7d")], iterations=50, seed=3)
    assert result.equity == 1.0
    assert result.iterations == 50


def test_several_opponents_make_winning_harder() -> None:
    hole = parse_cards("Qh Qd")
    one = range_equity(hole, (), [[1.0] * NUM_COMBOS], iterations=1_500, seed=4)
    three = range_equity(hole, (), [[1.0] * NUM_COMBOS] * 3, iterations=1_500, seed=4)
    assert three.equity < one.equity


def test_range_with_no_possible_hands_is_an_error() -> None:
    hole = parse_cards("As Ad")
    with pytest.raises(ValueError, match="no combos"):
        range_equity(hole, (), [_only("As Kc")], iterations=10, seed=5)


def test_fox_uses_inferred_ranges_in_multiway_pots() -> None:
    bot = CFRBot("Fox", store=StrategyStore(), seed=7)
    bot.observe(
        HandStarted(
            hand_number=1,
            seed=None,
            button=0,
            small_blind_seat=1,
            big_blind_seat=2,
            small_blind=50,
            big_blind=100,
            names=("a", "b", "c"),
            stacks=(10_000, 10_000, 10_000),
            dealt_in=(0, 1, 2),
        )
    )
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"])
    decision = bot.decide(obs)
    assert "vs 2 inferred ranges" in decision.reasoning
    assert decision.insight is not None
    assert decision.insight.tag == "ranges"
    assert decision.insight.equity is not None
    assert decision.insight.equity > 0.6

"""River subgame re-solve: equilibrium sanity + Fox integration."""

from __future__ import annotations

import pytest

from backend.arena.match import Match, MatchConfig
from backend.bots.registry import create_bot
from backend.cfr.river_solver import RiverSpot, bucketize, solve_river
from backend.engine.cards import parse_cards
from backend.engine.events import DecisionInsight
from backend.engine.ranges import COMBOS, NUM_COMBOS, board_strengths, combo_index

BOARD = parse_cards("Ah 7d 2c Ks 9d")


def _ranges(hero_lo: float, hero_hi: float) -> tuple[list[float], list[float]]:
    strengths = board_strengths(tuple(int(c) for c in BOARD))
    hero = [1.0 if (s >= 0.8 or 0 <= s < 0.15) else 0.0 for s in strengths]
    villain = [1.0 if hero_lo <= s < hero_hi else 0.0 for s in strengths]
    return hero, villain


def test_bucketize_orders_by_strength_and_blocks_board() -> None:
    hero, villain = _ranges(0.45, 0.85)
    bucket_of, hero_mass, villain_mass = bucketize(BOARD, hero, villain, 8)
    blocked = combo_index(*parse_cards("Ah Kd"))
    assert bucket_of[blocked] == -1
    nuts = combo_index(*parse_cards("Ad As"))
    air = combo_index(*parse_cards("4c 3h"))
    assert bucket_of[nuts] > bucket_of[air]
    assert sum(hero_mass) == pytest.approx(1.0)
    assert sum(villain_mass) == pytest.approx(1.0)


def test_solver_converges_with_tiny_exploitability() -> None:
    hero, villain = _ranges(0.45, 0.85)
    spot = RiverSpot(
        pot=1000, hero_bet=0, villain_bet=0, hero_stack=1000, villain_stack=1000, big_blind=100
    )
    solution = solve_river(BOARD, hero, villain, spot, buckets=12, iterations=300)
    assert solution.iterations == 300
    assert solution.exploit_pct < 1.0
    labels = [name for name, _ in solution.actions]
    assert labels[0] == "check"
    assert "all_in" in labels
    for row in solution.strategy:
        assert sum(row) == pytest.approx(1.0)


def test_nuts_bet_and_air_mixes_against_bluff_catchers() -> None:
    hero, villain = _ranges(0.45, 0.85)
    spot = RiverSpot(
        pot=1000, hero_bet=0, villain_bet=0, hero_stack=1000, villain_stack=1000, big_blind=100
    )
    solution = solve_river(BOARD, hero, villain, spot, buckets=12, iterations=400)
    nuts = solution.probs_for(combo_index(*parse_cards("Ad As")))
    check_p = nuts[0]
    assert check_p < 0.05  # value hands bet
    air = solution.probs_for(combo_index(*parse_cards("4c 3h")))
    assert air[0] > 0.05
    assert air[0] < 0.95


def test_facing_bet_offers_fold_call_raise() -> None:
    hero, villain = _ranges(0.45, 0.85)
    spot = RiverSpot(
        pot=1500,
        hero_bet=0,
        villain_bet=500,
        hero_stack=1500,
        villain_stack=1500,
        big_blind=100,
        raises_so_far=1,
    )
    solution = solve_river(BOARD, hero, villain, spot, buckets=10, iterations=200)
    labels = [name for name, _ in solution.actions]
    assert labels[:2] == ["fold", "call"]
    assert solution.exploit_pct < 2.0


def test_blocked_combo_cannot_be_looked_up() -> None:
    hero, villain = _ranges(0.45, 0.85)
    spot = RiverSpot(
        pot=1000, hero_bet=0, villain_bet=0, hero_stack=800, villain_stack=800, big_blind=100
    )
    solution = solve_river(BOARD, hero, villain, spot, buckets=8, iterations=50)
    with pytest.raises(ValueError, match="blocked"):
        solution.probs_for(combo_index(*parse_cards("Ah Kd")))
    assert len(COMBOS) == NUM_COMBOS


def test_requires_full_board() -> None:
    hero, villain = _ranges(0.0, 1.0)
    spot = RiverSpot(
        pot=100, hero_bet=0, villain_bet=0, hero_stack=100, villain_stack=100, big_blind=10
    )
    with pytest.raises(ValueError, match="five-card"):
        solve_river(BOARD[:4], hero, villain, spot)


def test_trace_records_converging_exploitability() -> None:
    full = [1.0] * NUM_COMBOS
    spot = RiverSpot(
        pot=100, hero_bet=0, villain_bet=0, hero_stack=200, villain_stack=200, big_blind=10
    )
    sol = solve_river(BOARD, full, full, spot, buckets=8, iterations=60, trace_at=(1, 10, 60))
    assert [t for t, _ in sol.trace] == [1, 10, 60]
    assert sol.trace[-1][1] == pytest.approx(sol.exploit_pct)
    assert sol.trace[-1][1] < sol.trace[0][1]


def test_fox_publishes_heat_and_resolves_rivers() -> None:
    events: list[object] = []
    fox = create_bot("professor", "Fox", seed=3)
    foe = create_bot("rule", "Rule", seed=4)
    Match(
        [fox, foe],
        MatchConfig(seed=7, starting_stack=2_000, small_blind=50, big_blind=100),
        listeners=[events.append],
    ).run(25)
    insights = [e for e in events if isinstance(e, DecisionInsight)]
    cfr = [e for e in insights if e.tag == "cfr"]
    assert cfr
    pre = next(e for e in cfr if e.heat_kind == "blueprint-preflop")
    assert len(pre.heat) == 10
    assert pre.heat_bucket is not None
    assert 0 <= pre.heat_bucket < 10
    for row in pre.heat:
        assert sum(row) == pytest.approx(1.0, abs=1e-3) or sum(row) == 0.0
    resolved = [e for e in insights if e.tag == "resolve"]
    for e in resolved:
        assert e.heat_kind == "river-resolve"
        assert e.solve_iters
        assert e.solve_iters >= 40
        assert e.exploit_pct is not None
        assert e.exploit_pct < 10
        assert len(e.heat) == 16

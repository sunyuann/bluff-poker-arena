"""Tests for card/bet abstraction and mapping onto real engine actions."""

from __future__ import annotations

from backend.cfr.abstraction import (
    ALL_IN,
    CHECK_CALL,
    FOLD,
    HALF_POT,
    POT,
    abstract_actions,
    abstract_to_raise_to,
    build_preflop_bucket_table,
    canonical_hand,
    hand_bucket,
    map_real_bet_to_abstract,
    postflop_bucket,
    preflop_bucket,
)
from backend.engine.actions import Action
from backend.engine.cards import parse_cards
from backend.tests.helpers import start


def test_canonical_hand_labels() -> None:
    assert canonical_hand(parse_cards("As Kh")) == "AKo"
    assert canonical_hand(parse_cards("As Ks")) == "AKs"
    assert canonical_hand(parse_cards("7c 7d")) == "77"
    assert canonical_hand(parse_cards("Kh As")) == "AKo"


def test_preflop_buckets_rank_strong_hands_higher() -> None:
    table = build_preflop_bucket_table(buckets=10, iterations=800, seed=1)
    assert table["AA"] == max(table.values())
    assert table["72o"] == min(table.values())
    assert table["AKs"] > table["22"]
    assert preflop_bucket(parse_cards("As Ad"), table) == table["AA"]


def test_postflop_bucket_monotonic_in_strength() -> None:
    board = parse_cards("Ah 7c 2d")
    strong = postflop_bucket(parse_cards("As 7s"), board, iterations=1_000, seed=2)
    weak = postflop_bucket(parse_cards("Kc Qd"), board, iterations=1_000, seed=2)
    assert strong > weak


def test_abstract_actions_check_fold_raise() -> None:
    assert abstract_actions(to_call=0, stack=100, pot=10, can_raise=True)[0] == CHECK_CALL
    assert FOLD in abstract_actions(to_call=10, stack=100, pot=30, can_raise=True)
    assert ALL_IN in abstract_actions(to_call=10, stack=100, pot=30, can_raise=True)
    assert HALF_POT in abstract_actions(to_call=0, stack=100, pot=20, can_raise=True)
    assert abstract_actions(to_call=10, stack=10, pot=30, can_raise=False) == (FOLD, CHECK_CALL)


def test_map_real_bet_to_nearest_abstract_size() -> None:
    assert map_real_bet_to_abstract(55, street_bet=0, to_call=0, stack=500, pot=100) == HALF_POT
    assert map_real_bet_to_abstract(110, street_bet=0, to_call=0, stack=500, pot=100) == POT
    assert map_real_bet_to_abstract(500, street_bet=0, to_call=0, stack=500, pot=100) == ALL_IN


def test_abstract_raise_maps_onto_legal_engine_action() -> None:
    """The abstract -> real raise-to amount must be accepted by the engine."""
    state, _ = start([10_000, 10_000], holes=["As Kd", "7c 2d"], button=0)
    legal = state.legal_actions()
    for action in (HALF_POT, POT, ALL_IN):
        raise_to = abstract_to_raise_to(action, street_bet=0, to_call=100, stack=10_000, pot=150)
        raise_to = legal.clamp_raise_to(raise_to)
        assert legal.is_legal(Action.raise_to(raise_to))


def test_hand_bucket_preflop_vs_postflop() -> None:
    hole = parse_cards("As Ad")
    table = build_preflop_bucket_table(iterations=200, seed=0)
    assert preflop_bucket(hole, table) == table["AA"]
    board = parse_cards("Kh 9c 2d")
    assert 0 <= postflop_bucket(hole, board, iterations=200, seed=0) < 5
    assert 0 <= hand_bucket(hole, board) < 5

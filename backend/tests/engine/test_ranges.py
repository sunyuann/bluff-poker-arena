"""Bayesian range inference from public actions."""

from __future__ import annotations

import pytest

from backend.arena.match import Match, MatchConfig
from backend.arena.serialize import event_from_dict, event_to_dict
from backend.bots.random_bot import RandomBot
from backend.bots.rule_bot import RuleBot
from backend.engine.actions import ActionType
from backend.engine.cards import FULL_DECK, parse_cards
from backend.engine.events import (
    BlindPosted,
    HandStarted,
    PlayerActed,
    RangeUpdate,
    StreetDealt,
)
from backend.engine.observation import Street
from backend.engine.ranges import (
    COMBO_CLASS,
    COMBOS,
    GRID_LABELS,
    NUM_CLASSES,
    NUM_COMBOS,
    RangeTracker,
    action_likelihood,
    board_strengths,
    class_index,
    combo_index,
)


def _started() -> HandStarted:
    return HandStarted(
        hand_number=1,
        seed=1,
        button=0,
        small_blind_seat=0,
        big_blind_seat=1,
        small_blind=50,
        big_blind=100,
        names=("A", "B"),
        stacks=(10_000, 10_000),
        dealt_in=(0, 1),
    )


def _acted(seat: int, action: ActionType, added: int, total: int, pot: int) -> PlayerActed:
    return PlayerActed(
        seat=seat,
        street=Street.PREFLOP,
        action=action,
        added=added,
        street_total=total,
        all_in=False,
        pot=pot,
    )


def test_grid_labels_and_indices() -> None:
    assert len(GRID_LABELS) == NUM_CLASSES
    assert GRID_LABELS[0] == "AA"
    assert GRID_LABELS[1] == "AKs"
    assert GRID_LABELS[13] == "AKo"
    assert GRID_LABELS[-1] == "22"
    ak_s = parse_cards("As Ks")
    ak_o = parse_cards("As Kd")
    assert GRID_LABELS[class_index(*ak_s)] == "AKs"
    assert GRID_LABELS[class_index(*ak_o)] == "AKo"


def test_combo_index_matches_enumeration() -> None:
    assert len(COMBOS) == NUM_COMBOS
    for i in (0, 1, 50, 51, 700, 1325):
        a, b = COMBOS[i]
        assert combo_index(a, b) == i
        assert combo_index(b, a) == i
    assert sum(1 for c in COMBO_CLASS if GRID_LABELS[c] == "AA") == 6


def test_preflop_strength_orders_hands() -> None:
    strengths = board_strengths(())
    aces = combo_index(*parse_cards("As Ac"))
    trash = combo_index(*parse_cards("7s 2d"))
    assert strengths[aces] > 0.95
    assert strengths[trash] < 0.1


def test_postflop_strength_blocks_board_and_ranks_made_hands() -> None:
    board = tuple(int(c) for c in parse_cards("Ah 7d 2c Ks 9d"))
    strengths = board_strengths(board)
    blocked = combo_index(*parse_cards("Ah Kd"))
    assert strengths[blocked] == -1
    top_pair = combo_index(*parse_cards("Ad Qc"))
    air = combo_index(*parse_cards("4c 3h"))
    assert strengths[top_pair] > strengths[air]


def test_likelihood_is_a_distribution() -> None:
    for strength in (0.05, 0.5, 0.95):
        for to_call in (0, 100):
            total = sum(
                action_likelihood(strength, kind, to_call=to_call, pot_before=200, size=0.66)
                for kind in ("fold", "passive", "aggr")
                if not (to_call == 0 and kind == "fold")
            )
            assert total == pytest.approx(1.0, abs=1e-9)


def test_raise_narrows_range_upward_and_fold_never_updates() -> None:
    tracker = RangeTracker()
    tracker.observe(_started())
    tracker.observe(BlindPosted(0, "small", 50))
    tracker.observe(BlindPosted(1, "big", 100))
    updates = tracker.observe(_acted(0, ActionType.RAISE, 250, 300, 400))
    assert len(updates) == 1
    update = updates[0]
    assert update.seat == 0
    assert update.strength > 0.6  # raising range is above-average
    assert update.combos < NUM_COMBOS
    assert sum(update.mass) == pytest.approx(1.0, abs=1e-3)
    # Per-combo density: AA has 6 combos, 72o has 12.
    aa = update.mass[GRID_LABELS.index("AA")] / 6
    trash = update.mass[GRID_LABELS.index("72o")] / 12
    assert aa > trash * 5
    # The other seat is still uniform.
    assert tracker.observe(_acted(1, ActionType.FOLD, 0, 100, 400)) == []
    assert 1 not in tracker.live


def test_board_card_removes_blocked_combos() -> None:
    tracker = RangeTracker()
    tracker.observe(_started())
    board = parse_cards("As Kd 2c")
    updates = tracker.observe(StreetDealt(street=Street.FLOP, cards=board, board=board))
    assert {u.seat for u in updates} == {0, 1}
    weights = tracker.range_of(0)
    assert weights is not None
    blocked = combo_index(*parse_cards("As Qc"))
    assert weights[blocked] == 0.0
    # Only one ace of spades exists: "AA" has fewer live combos than before.
    aa = updates[0].mass[GRID_LABELS.index("AA")]
    assert 0 < aa < 6 / NUM_COMBOS


def test_range_update_round_trips() -> None:
    mass = tuple([1.0 / NUM_CLASSES] * NUM_CLASSES)
    event = RangeUpdate(
        seat=1, street=Street.TURN, mass=mass, combos=400.5, strength=0.61, cause="raise"
    )
    restored = event_from_dict(event_to_dict(event))
    assert isinstance(restored, RangeUpdate)
    assert restored.street is Street.TURN
    assert restored.mass == pytest.approx(mass)
    assert restored.cause == "raise"
    assert event.visible_to(0)
    assert event.visible_to(None)


def test_match_publishes_range_updates() -> None:
    events: list[object] = []
    bots = [RuleBot("Rule"), RandomBot("Rand", seed=3)]
    Match(
        bots,
        MatchConfig(seed=5, track_ranges=True),
        listeners=[events.append],
    ).run(8)
    updates = [e for e in events if isinstance(e, RangeUpdate)]
    assert updates
    for update in updates:
        assert sum(update.mass) == pytest.approx(1.0, abs=1e-2)
    kinds = {u.cause for u in updates}
    assert kinds & {"call", "raise", "check", "bet", "board"}


def test_ranges_off_by_default() -> None:
    events: list[object] = []
    Match(
        [RuleBot("Rule"), RandomBot("Rand", seed=3)],
        MatchConfig(seed=5),
        listeners=[events.append],
    ).run(3)
    assert not any(isinstance(e, RangeUpdate) for e in events)
    assert len(FULL_DECK) == 52

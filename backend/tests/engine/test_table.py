import pytest

from backend.engine.actions import Action
from backend.engine.cards import Card
from backend.engine.state import GameState
from backend.engine.table import Table


def fold_or_check_down(state: GameState) -> None:
    while not state.is_complete:
        legal = state.legal_actions()
        state.apply_action(Action.check() if legal.can_check else Action.fold())


def test_button_rotates_each_hand() -> None:
    table = Table(["A", "B", "C"], [1000] * 3, small_blind=50, big_blind=100, button=1)
    buttons = []
    for _ in range(4):
        state, _ = table.start_hand()
        buttons.append(state.button)
        fold_or_check_down(state)
        table.end_hand(state)
    assert buttons == [1, 2, 0, 1]
    assert table.hand_number == 4


def test_button_skips_busted_seats() -> None:
    table = Table(["A", "B", "C", "D"], [1000, 0, 1000, 1000], small_blind=50, big_blind=100)
    buttons = []
    for _ in range(3):
        state, _ = table.start_hand()
        buttons.append(state.button)
        assert not state.players[1].dealt_in
        assert 1 not in (state.small_blind_seat, state.big_blind_seat)
        fold_or_check_down(state)
        table.end_hand(state)
    assert buttons == [0, 2, 3]


def test_stacks_carry_over_between_hands() -> None:
    table = Table(["A", "B"], [1000, 1000], small_blind=50, big_blind=100)
    state, _ = table.start_hand()
    state.apply_action(Action.fold())  # button/SB folds
    table.end_hand(state)
    assert table.stacks == [950, 1050]


def test_same_seed_same_session() -> None:
    def deal_sequence(seed: int) -> list[tuple[Card, ...]]:
        table = Table(["A", "B", "C"], [1000] * 3, small_blind=50, big_blind=100, seed=seed)
        holes: list[tuple[Card, ...]] = []
        for _ in range(5):
            state, _ = table.start_hand()
            holes.append(tuple(c for p in state.players for c in p.hole_cards))
            fold_or_check_down(state)
            table.end_hand(state)
        return holes

    assert deal_sequence(1) == deal_sequence(1)
    assert deal_sequence(1) != deal_sequence(2)


def test_hand_lifecycle_is_enforced() -> None:
    table = Table(["A", "B"], [1000, 1000], small_blind=50, big_blind=100)
    state, _ = table.start_hand()
    with pytest.raises(RuntimeError, match="not complete"):
        table.end_hand(state)
    with pytest.raises(RuntimeError, match="not been ended"):
        table.start_hand()
    with pytest.raises(RuntimeError, match="during a hand"):
        table.set_stack(0, 5)


def test_cannot_start_with_one_funded_player() -> None:
    table = Table(["A", "B"], [1000, 0], small_blind=50, big_blind=100)
    assert not table.can_start_hand
    with pytest.raises(RuntimeError, match="at least two"):
        table.start_hand()

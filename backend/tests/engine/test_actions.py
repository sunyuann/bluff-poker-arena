"""Legal-action checks and correction of illegal requests to the nearest legal action."""

import pytest

from backend.engine.actions import Action, ActionType, LegalActions

A = ActionType

FACING_BET = LegalActions(
    can_check=False, call_amount=200, raise_type=A.RAISE, min_raise_to=600, max_raise_to=2000
)
UNOPENED = LegalActions(
    can_check=True, call_amount=0, raise_type=A.BET, min_raise_to=100, max_raise_to=2000
)
CANNOT_RAISE = LegalActions(
    can_check=False, call_amount=200, raise_type=None, min_raise_to=400, max_raise_to=400
)
CHECK_ONLY = LegalActions(
    can_check=True, call_amount=0, raise_type=None, min_raise_to=0, max_raise_to=0
)


def test_non_aggressive_amount_is_normalised() -> None:
    assert Action(A.CALL, 500).amount == 0
    assert str(Action.raise_to(300)) == "raise 300"


def test_is_legal() -> None:
    assert FACING_BET.is_legal(Action.fold())
    assert FACING_BET.is_legal(Action.call())
    assert FACING_BET.is_legal(Action.raise_to(600))
    assert FACING_BET.is_legal(Action.raise_to(2000))
    assert not FACING_BET.is_legal(Action.raise_to(599))
    assert not FACING_BET.is_legal(Action.bet(600))
    assert not FACING_BET.is_legal(Action.check())
    assert not UNOPENED.is_legal(Action.fold())
    assert not UNOPENED.is_legal(Action.call())


@pytest.mark.parametrize(
    ("legal", "requested", "expected"),
    [
        (UNOPENED, Action.fold(), Action.check()),
        (FACING_BET, Action.check(), Action.fold()),
        (UNOPENED, Action.call(), Action.check()),
        (UNOPENED, Action.raise_to(300), Action.bet(300)),
        (FACING_BET, Action.bet(800), Action.raise_to(800)),
        (FACING_BET, Action.raise_to(300), Action.raise_to(600)),
        (FACING_BET, Action.raise_to(10_000), Action.raise_to(2000)),
        (FACING_BET, Action.raise_to(-5), Action.raise_to(600)),
        (CANNOT_RAISE, Action.raise_to(1000), Action.call()),
        (CHECK_ONLY, Action.bet(100), Action.check()),
    ],
)
def test_correction_to_nearest_legal(
    legal: LegalActions, requested: Action, expected: Action
) -> None:
    corrected, note = legal.correct(requested.type, requested.amount)
    assert corrected == expected
    assert note is not None
    assert legal.is_legal(corrected)


def test_legal_actions_pass_through_unchanged() -> None:
    assert FACING_BET.correct(A.RAISE, 700) == (Action.raise_to(700), None)
    assert UNOPENED.correct(A.CHECK) == (Action.check(), None)


def test_safe_defaults() -> None:
    assert FACING_BET.safe_default() == Action.fold()
    assert UNOPENED.safe_default() == Action.check()
    assert FACING_BET.passive_action() == Action.call()

"""Blinds, action order, minimum raises, and re-opening of betting."""

import pytest

from backend.engine.actions import Action, ActionType, IllegalActionError
from backend.engine.events import BlindPosted, StreetDealt
from backend.engine.observation import Street
from backend.engine.state import GameState
from backend.tests.helpers import awards, play, returned, stacks, start


def test_three_handed_blinds_and_preflop_order() -> None:
    state, events = start([1000, 1000, 1000], button=0)
    blinds = [(e.seat, e.blind, e.amount) for e in events if isinstance(e, BlindPosted)]
    assert blinds == [(1, "small", 50), (2, "big", 100)]
    assert state.to_act == 0  # under the gun = left of the big blind
    assert state.pot == 150


def test_heads_up_button_posts_small_blind_and_acts_first_preflop_last_after() -> None:
    state, _ = start([1000, 1000], button=1)
    assert (state.small_blind_seat, state.big_blind_seat) == (1, 0)
    assert state.to_act == 1
    play(state, "1: call", "0: check")
    assert state.street is Street.FLOP
    assert state.to_act == 0  # big blind acts first after the flop


def test_postflop_action_starts_left_of_button() -> None:
    state, _ = start([1000] * 4, button=2)
    # SB = 3, BB = 0, UTG = 1
    play(state, "1: call", "2: call", "3: call", "0: check")
    assert state.street is Street.FLOP
    assert state.to_act == 3


def test_big_blind_gets_option_when_limped_to() -> None:
    state, _ = start([1000, 1000, 1000], button=0)
    play(state, "0: call", "1: call")
    assert state.to_act == 2
    legal = state.legal_actions()
    assert legal.can_check
    assert legal.raise_type is ActionType.RAISE
    assert legal.min_raise_to == 200
    play(state, "2: raise 400")
    assert state.to_act == 0  # limpers face a full raise, so action continues


def test_min_raise_tracks_the_last_raise_size() -> None:
    state, _ = start([5000, 5000, 5000], button=0)
    assert state.legal_actions().min_raise_to == 200  # BB 100 + raise of 100
    play(state, "0: raise 300")  # raise by 200
    assert state.legal_actions().min_raise_to == 500
    play(state, "1: raise 800")  # raise by 500
    assert state.legal_actions().min_raise_to == 1300


def test_min_bet_postflop_is_one_big_blind() -> None:
    state, _ = start([1000, 1000], button=0)
    play(state, "0: call", "1: check")
    legal = state.legal_actions()
    assert legal.raise_type is ActionType.BET
    assert legal.min_raise_to == 100


def test_raise_below_minimum_is_rejected_and_state_unchanged() -> None:
    state, _ = start([1000, 1000, 1000], button=0)
    with pytest.raises(IllegalActionError):
        state.apply_action(Action.raise_to(150))
    with pytest.raises(IllegalActionError):
        state.apply_action(Action.check())
    assert state.to_act == 0
    assert stacks(state) == [1000, 950, 900]


def test_player_who_cannot_cover_the_bet_may_only_call_all_in_or_fold() -> None:
    state, _ = start([250, 1000, 1000], button=0)
    play(state, "0: call", "1: call", "2: raise 400")
    legal = state.legal_actions()
    assert legal.call_amount == 150  # seat 0's whole remaining stack
    assert legal.raise_type is None


def test_all_in_for_less_than_a_min_raise_is_allowed() -> None:
    state, _ = start([280, 1000, 1000], button=0)
    legal = state.legal_actions()
    assert (legal.min_raise_to, legal.max_raise_to) == (200, 280)

    state, _ = start([700, 1000, 1000], button=0)
    play(state, "0: raise 200", "1: call", "2: raise 600")
    legal = state.legal_actions()
    # A full re-raise would be to 1000; seat 0 can still shove for 700.
    assert legal.raise_type is ActionType.RAISE
    assert (legal.min_raise_to, legal.max_raise_to) == (700, 700)
    play(state, "0: raise 700")
    assert state.players[0].is_all_in


def test_incomplete_all_in_raise_does_not_reopen_betting() -> None:
    state, _ = start([1000, 350, 1000], button=0)  # SB has only 350
    play(state, "0: raise 300")  # full raise by 200
    play(state, "1: raise 350")  # all-in, only +50: incomplete
    legal = state.legal_actions()
    assert state.to_act == 2
    assert legal.raise_type is ActionType.RAISE  # BB hasn't acted, so it may raise
    assert legal.min_raise_to == 550  # 350 + last full raise (200)
    play(state, "2: call")
    legal = state.legal_actions()
    assert state.to_act == 0
    assert legal.call_amount == 50
    assert legal.raise_type is None  # already acted and faces only +50 < 200


def test_incomplete_raises_that_add_up_to_a_full_raise_reopen_betting() -> None:
    # Seats: button 0, SB 1, BB 2, then 3 and 4.
    state, _ = start([220, 1000, 1000, 1000, 160], button=0)
    play(state, "3: call")  # 100
    play(state, "4: raise 160")  # all-in, +60 (incomplete)
    play(state, "0: raise 220")  # all-in, +60 (incomplete), +120 over seat 3's call
    play(state, "1: fold", "2: call")
    assert state.to_act == 3
    assert state.legal_actions().raise_type is ActionType.RAISE


def test_incomplete_raises_short_of_a_full_raise_keep_betting_closed() -> None:
    state, _ = start([190, 1000, 1000, 1000, 160], button=0)
    play(state, "3: call", "4: raise 160", "0: raise 190", "1: fold", "2: call")
    assert state.to_act == 3
    assert state.legal_actions().raise_type is None  # faces +90 < 100


def test_everyone_folds_to_big_blind() -> None:
    state, _ = start([1000, 1000, 1000], button=0)
    events = play(state, "0: fold", "1: fold")
    assert state.is_complete
    assert returned(events) == [(2, 50)]
    assert awards(events) == [(100, (2,), (100,))]
    assert stacks(state) == [1000, 950, 1050]


def test_uncontested_postflop_bet_is_returned() -> None:
    state, _ = start([1000, 1000], button=0)
    play(state, "0: call", "1: check", "1: bet 300")
    events = play(state, "0: fold")
    assert returned(events) == [(1, 300)]
    assert stacks(state) == [900, 1100]


def test_check_down_deals_every_street() -> None:
    state, _ = start([1000, 1000], button=0, holes=["As Ks", "2c 7d"], board="Ah 9c 4d 3s 8h")
    events = play(state, "0: call", "1: check")
    for _ in range(3):
        events += play(state, "check", "check")
    dealt = [e for e in events if isinstance(e, StreetDealt)]
    assert [e.street for e in dealt] == [Street.FLOP, Street.TURN, Street.RIVER]
    assert state.is_complete
    assert state.street is Street.SHOWDOWN
    assert stacks(state) == [1100, 900]


def test_short_small_blind_is_all_in() -> None:
    state, events = start([1000, 30, 1000], button=0)
    assert BlindPosted(seat=1, blind="small", amount=30) in events
    assert state.players[1].is_all_in
    assert state.legal_actions().call_amount == 100


def test_short_big_blind_does_not_force_small_blind_to_act() -> None:
    # The BB is all-in for 40. The SB already has 50 in, nobody can respond to
    # a raise, so the hand runs out immediately and 10 comes back to the SB.
    state, events = start([1000, 40], button=0, holes=["2c 3d", "Ac Ad"], board="Kh 9c 4d 7s 8h")
    assert state.is_complete
    assert returned(events) == [(0, 10)]
    assert stacks(state) == [960, 80]


def test_short_big_blind_others_still_call_the_full_blind() -> None:
    state, _ = start([1000, 1000, 40], button=0)
    legal = state.legal_actions()
    assert legal.call_amount == 100


def test_observation_requires_the_acting_seat() -> None:
    state, _ = start([1000, 1000, 1000], button=0)
    with pytest.raises(IllegalActionError):
        state.observation_for(1)


@pytest.mark.parametrize(
    ("seat_stacks", "button", "small_blind", "message"),
    [
        ([1000, 0], 0, 50, "at least two"),
        ([1000, 1000], 2, 50, "button"),
        ([1000, 0, 1000], 1, 50, "button"),
        ([1000, 1000], 0, 200, "blinds"),
        ([1000, -1, 1000], 0, 50, "negative"),
    ],
)
def test_invalid_hand_setup(
    seat_stacks: list[int], button: int, small_blind: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        GameState.start(
            names=[f"P{i}" for i in range(len(seat_stacks))],
            stacks=seat_stacks,
            button=button,
            small_blind=small_blind,
            big_blind=100,
        )


def test_raise_not_offered_when_no_opponent_can_call_it() -> None:
    """Regression test, found by the PokerKit differential test.

    Seats 5 and 0 are all-in for different amounts, and seat 1 folds. Seat 3 is
    still live but covered, so it cannot call anything above 2394. A raise by
    seat 2 could not be matched by anyone, so it must not be offered.
    """
    state, _ = start([2394, 575, 2417, 144, 74, 1945], button=2)
    play(state, "5: raise 1945", "0: raise 2394", "1: fold")
    assert state.to_act == 2
    legal = state.legal_actions()
    assert legal.raise_type is None
    assert legal.call_amount == 2394

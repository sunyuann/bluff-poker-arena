"""Differential test: our showdown payouts against PokerKit.

Random multi-way hands with uneven stacks, biased toward all-ins so that side
pots are common. Each finished engine hand is replayed in PokerKit with the
same hole cards, board and actions, and final stacks must match seat by seat.
PokerKit is an independent implementation of the side-pot and payout rules.

Two known, deliberate rule differences are kept out of the comparison, and
they are covered by unit tests in ``tests/engine`` instead:

* A big blind that is all-in for less than a full blind. We keep the full big
  blind as the amount to call (the standard rule); PokerKit uses the largest
  amount actually posted. Avoided by giving every seat at least a big blind.
* Odd chips in a split pot. We give one odd chip to each of the winners closest
  to the left of the button, in turn; PokerKit gives the odd chips to the first
  winner. Hands with an odd-chip split are skipped and counted.
"""

import random
from dataclasses import dataclass

import pytest

from backend.engine.actions import Action
from backend.engine.events import Event, PotAwarded
from backend.engine.state import GameState
from backend.tests.differential.pokerkit_bridge import replay_in_pokerkit


def random_all_in_biased_action(state: GameState, rng: random.Random) -> Action:
    """A legal action, weighted toward shoves so that all-ins are frequent."""
    legal = state.legal_actions()
    roll = rng.random()
    if legal.raise_type is not None and roll < 0.5:
        return Action(legal.raise_type, legal.max_raise_to)  # shove
    if legal.raise_type is not None and roll < 0.6:
        return Action(legal.raise_type, rng.randint(legal.min_raise_to, legal.max_raise_to))
    if legal.can_fold and roll < 0.75:
        return Action.fold()
    return legal.passive_action()


def play_random_hand(rng: random.Random, seats: int) -> tuple[GameState, list[Event]]:
    # Every seat starts with at least a full big blind (see the module docstring).
    stacks = [rng.randint(100, 3000) for _ in range(seats)]
    state, events = GameState.start(
        names=[f"P{i}" for i in range(seats)],
        stacks=stacks,
        button=rng.randrange(seats),
        small_blind=50,
        big_blind=100,
        seed=rng.getrandbits(32),
    )
    while not state.is_complete:
        assert state.to_act is not None
        events += state.apply_action(random_all_in_biased_action(state, rng))
    return state, events


def _has_odd_chip_split(events: list[Event]) -> bool:
    return any(
        isinstance(e, PotAwarded) and len(e.winners) > 1 and e.amount % len(e.winners) != 0
        for e in events
    )


@dataclass(frozen=True, slots=True)
class PayoutComparison:
    compared: int = 0
    skipped_odd_chip: int = 0
    side_pot_hands: int = 0


def compare_payouts(num_hands: int, seed: int) -> PayoutComparison:
    rng = random.Random(seed)
    compared = skipped = side_pot_hands = 0
    for hand_number in range(num_hands):
        seats = rng.randint(2, 6)
        state, events = play_random_hand(rng, seats)
        engine_stacks = tuple(p.stack for p in state.players)
        if any(isinstance(e, PotAwarded) and e.pot_index > 0 for e in events):
            side_pot_hands += 1
        if _has_odd_chip_split(events):
            skipped += 1
            continue
        pokerkit_stacks = replay_in_pokerkit(state).stacks
        assert engine_stacks == pokerkit_stacks, (
            f"hand {hand_number}: engine {engine_stacks} vs PokerKit {pokerkit_stacks}\n"
            f"starting stacks {state.starting_stacks}, button {state.button}, "
            f"board {state.board}, holes {[p.hole_cards for p in state.players]}"
        )
        compared += 1
    return PayoutComparison(compared, skipped, side_pot_hands)


def test_payouts_match_pokerkit_fast() -> None:
    result = compare_payouts(num_hands=300, seed=11)
    # Coverage guards: the test must not pass vacuously.
    assert result.compared >= 280
    assert result.side_pot_hands >= 60


@pytest.mark.slow
def test_payouts_match_pokerkit_on_many_hands() -> None:
    result = compare_payouts(num_hands=5000, seed=2025)
    assert result.compared >= 4900
    assert result.side_pot_hands >= 1000

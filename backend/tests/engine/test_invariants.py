"""Property-style tests over thousands of random hands.

Hand-written scenarios only cover the cases we think of. These tests play
random legal actions with deliberately uneven, often tiny, stacks (so side
pots are common) and check invariants after every single action.
"""

import dataclasses
import random

from backend.engine.actions import Action, ActionType
from backend.engine.cards import Card
from backend.engine.events import Event, HandEnded, HoleCardsDealt, PotAwarded
from backend.engine.state import GameState


def random_action(state: GameState, rng: random.Random) -> Action:
    legal = state.legal_actions()
    options = [Action.check() if legal.can_check else Action.call()]
    if legal.can_fold:
        options.append(Action.fold())
    if legal.raise_type is not None:
        amount = rng.choice(
            [
                legal.min_raise_to,
                legal.max_raise_to,
                rng.randint(legal.min_raise_to, legal.max_raise_to),
            ]
        )
        options.append(Action(legal.raise_type, amount))
    return rng.choice(options)


def random_hand(rng: random.Random) -> tuple[GameState, list[Event], list[Action]]:
    seats = rng.randint(2, 9)
    stacks = [
        rng.choice([0, 1, 30, 50, 99, 100, 150, 400, 1000, rng.randint(1, 3000)])
        for _ in range(seats)
    ]
    while sum(1 for s in stacks if s > 0) < 2:
        stacks[rng.randrange(seats)] = rng.randint(1, 3000)
    button = rng.choice([i for i, s in enumerate(stacks) if s > 0])
    state, events = GameState.start(
        names=[f"P{i}" for i in range(seats)],
        stacks=stacks,
        button=button,
        small_blind=50,
        big_blind=100,
        seed=rng.getrandbits(32),
    )
    actions: list[Action] = []
    total = sum(stacks)
    while not state.is_complete:
        assert state.total_chips == total
        legal = state.legal_actions()
        assert legal.min_raise_to <= legal.max_raise_to or legal.raise_type is None
        action = random_action(state, rng)
        actions.append(action)
        events += state.apply_action(action)
        assert all(p.stack >= 0 for p in state.players)
    return state, events, actions


def test_random_hands_preserve_invariants() -> None:
    rng = random.Random(2024)
    for _ in range(3000):
        state, events, _ = random_hand(rng)
        start_total = sum(state.starting_stacks)

        # Chips are conserved exactly.
        assert sum(p.stack for p in state.players) == start_total
        ended = [e for e in events if isinstance(e, HandEnded)]
        assert len(ended) == 1
        assert sum(ended[0].net) == 0

        # Everything committed was awarded.
        awarded = sum(e.amount for e in events if isinstance(e, PotAwarded))
        assert awarded == sum(p.total_bet for p in state.players)

        # Side-pot law: a player can win at most, from each opponent, what
        # they themselves put in.
        contributions = [p.total_bet for p in state.players]
        for p in state.players:
            cap = sum(
                min(contributions[p.seat], c) for j, c in enumerate(contributions) if j != p.seat
            )
            assert ended[0].net[p.seat] <= cap

        # Folded players and sitting-out players never win chips.
        for e in events:
            if isinstance(e, PotAwarded):
                assert all(state.players[w].is_live for w in e.winners)


def test_same_seed_and_actions_replay_identically() -> None:
    rng = random.Random(7)
    for _ in range(200):
        original, events, actions = random_hand(rng)
        replay, replay_events = GameState.start(
            names=[p.name for p in original.players],
            stacks=original.starting_stacks,
            button=original.button,
            small_blind=50,
            big_blind=100,
            seed=original.seed,
        )
        for action in actions:
            replay_events += replay.apply_action(action)
        assert replay_events == events


def _cards_in(obj: object) -> set[Card]:
    """Every Card reachable from a (nested) dataclass/tuple observation."""
    if isinstance(obj, Card):
        return {obj}
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return set().union(*(_cards_in(getattr(obj, f.name)) for f in dataclasses.fields(obj)))
    if isinstance(obj, tuple | list):
        return set().union(*(_cards_in(x) for x in obj)) if obj else set()
    return set()


def test_observations_never_leak_other_hole_cards() -> None:
    rng = random.Random(11)
    for _ in range(300):
        state, _ = GameState.start(
            names=["A", "B", "C", "D"],
            stacks=[1000, 1000, 1000, 1000],
            button=rng.randrange(4),
            small_blind=50,
            big_blind=100,
            seed=rng.getrandbits(32),
        )
        while not state.is_complete:
            seat = state.to_act
            assert seat is not None
            observation = state.observation_for(seat)
            visible = set(observation.hole_cards) | set(observation.board)
            assert _cards_in(observation) <= visible
            assert set(observation.hole_cards) == set(state.players[seat].hole_cards)
            state.apply_action(random_action(state, rng))


def test_hole_card_events_are_private() -> None:
    _, events = GameState.start(
        names=["A", "B", "C"], stacks=[1000] * 3, button=0, small_blind=50, big_blind=100, seed=3
    )
    dealt = [e for e in events if isinstance(e, HoleCardsDealt)]
    assert len(dealt) == 3
    for e in dealt:
        assert e.visible_to(e.seat)
        assert e.visible_to(None)  # spectators
        assert not any(e.visible_to(s) for s in range(3) if s != e.seat)


def test_raises_are_never_offered_when_nobody_can_respond() -> None:
    rng = random.Random(5)
    for _ in range(500):
        state, _ = GameState.start(
            names=["A", "B", "C"],
            stacks=[rng.randint(1, 500) for _ in range(3)],
            button=0,
            small_blind=50,
            big_blind=100,
            seed=rng.getrandbits(32),
        )
        while not state.is_complete:
            legal = state.legal_actions()
            seat = state.to_act
            others_can_act = any(p.can_act for p in state.players if p.seat != seat)
            if not others_can_act:
                assert legal.raise_type is None
            if legal.raise_type is ActionType.BET:
                assert state.current_bet == 0
            state.apply_action(random_action(state, rng))

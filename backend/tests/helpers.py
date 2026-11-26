"""Helpers for writing readable engine scenarios with stacked decks."""

from __future__ import annotations

from collections.abc import Sequence

from backend.engine.actions import Action, ActionType
from backend.engine.cards import Deck, parse_cards
from backend.engine.events import Event, PotAwarded, UncalledBetReturned
from backend.engine.state import GameState


def stacked_deck(holes: Sequence[str], board: str = "") -> Deck:
    """Deck for the engine's dealing order: each dealt-in seat (in seat order)
    gets two consecutive cards, then the flop, turn, and river."""
    top = [card for hole in holes for card in parse_cards(hole)]
    top += parse_cards(board)
    return Deck.stacked(top)


def start(
    stacks: Sequence[int],
    *,
    holes: Sequence[str] | None = None,
    board: str = "",
    button: int = 0,
    small_blind: int = 50,
    big_blind: int = 100,
    names: Sequence[str] | None = None,
) -> tuple[GameState, list[Event]]:
    deck = stacked_deck(holes, board) if holes is not None else None
    return GameState.start(
        names=names or [f"P{i}" for i in range(len(stacks))],
        stacks=stacks,
        button=button,
        small_blind=small_blind,
        big_blind=big_blind,
        deck=deck,
        seed=0,
    )


def parse_action(text: str) -> Action:
    """``"fold"``, ``"check"``, ``"call"``, ``"bet 200"``, ``"raise 600"``."""
    parts = text.split()
    kind = ActionType(parts[0])
    return Action(kind, int(parts[1]) if len(parts) > 1 else 0)


def play(state: GameState, *script: str) -> list[Event]:
    """Apply actions in order, asserting the expected seat acts when given as
    ``"<seat>: <action>"``. Returns all events produced."""
    events: list[Event] = []
    for line in script:
        if ":" in line:
            seat_text, action_text = line.split(":", 1)
            assert state.to_act == int(seat_text), (
                f"expected seat {seat_text} to act, but it is seat {state.to_act}"
            )
        else:
            action_text = line
        events += state.apply_action(parse_action(action_text.strip()))
    return events


def awards(events: Sequence[Event]) -> list[tuple[int, tuple[int, ...], tuple[int, ...]]]:
    """(amount, winners, shares) for each pot awarded."""
    return [(e.amount, e.winners, e.shares) for e in events if isinstance(e, PotAwarded)]


def returned(events: Sequence[Event]) -> list[tuple[int, int]]:
    return [(e.seat, e.amount) for e in events if isinstance(e, UncalledBetReturned)]


def stacks(state: GameState) -> list[int]:
    return [p.stack for p in state.players]

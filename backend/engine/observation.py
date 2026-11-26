"""What a single player is allowed to see when deciding.

A :class:`PlayerObservation` is a frozen snapshot. It never holds another
player's hole cards, so bots cannot cheat even by accident.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from backend.engine.actions import ActionType, LegalActions
from backend.engine.cards import Card


class Street(IntEnum):
    PREFLOP = 0
    FLOP = 1
    TURN = 2
    RIVER = 3
    SHOWDOWN = 4

    @property
    def label(self) -> str:
        return self.name.lower()


@dataclass(frozen=True, slots=True)
class PublicPlayer:
    """Public information about one seat."""

    seat: int
    name: str
    stack: int
    street_bet: int
    total_bet: int
    dealt_in: bool
    folded: bool
    all_in: bool

    @property
    def in_hand(self) -> bool:
        return self.dealt_in and not self.folded


@dataclass(frozen=True, slots=True)
class ActionRecord:
    """One voluntary action in the public hand history (blinds are not included)."""

    seat: int
    street: Street
    action: ActionType
    added: int
    street_total: int
    all_in: bool


@dataclass(frozen=True, slots=True)
class PlayerObservation:
    hand_number: int
    seat: int
    hole_cards: tuple[Card, ...]
    board: tuple[Card, ...]
    street: Street
    button: int
    small_blind: int
    big_blind: int
    pot: int  # every chip committed this hand, including the current street
    current_bet: int  # highest wager on this street
    players: tuple[PublicPlayer, ...]  # indexed by seat
    history: tuple[ActionRecord, ...]
    legal: LegalActions

    @property
    def me(self) -> PublicPlayer:
        return self.players[self.seat]

    @property
    def to_call(self) -> int:
        return self.legal.call_amount

    @property
    def opponents_in_hand(self) -> tuple[PublicPlayer, ...]:
        return tuple(p for p in self.players if p.in_hand and p.seat != self.seat)

    @property
    def pot_odds(self) -> float:
        """Fraction of the final pot this player must contribute to call (0 if free)."""
        if self.to_call == 0:
            return 0.0
        return self.to_call / (self.pot + self.to_call)

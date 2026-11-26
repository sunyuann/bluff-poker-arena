"""Immutable game events.

The engine *returns* events and never performs I/O. Later phases put them on
one event bus that feeds the WebSocket stream, the database, and the replay
system.

Every event says who may see it via :meth:`Event.visible_to`. Hole cards and
bot reasoning are private to one seat. Spectator views (seat ``None``) see
everything.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from backend.engine.actions import ActionType
from backend.engine.cards import Card
from backend.engine.observation import Street


@dataclass(frozen=True, slots=True)
class Event:
    kind: ClassVar[str] = "event"

    def visible_to(self, seat: int | None) -> bool:
        """Whether a player in ``seat`` may see this event (``None`` = spectator)."""
        return True


@dataclass(frozen=True, slots=True)
class HandStarted(Event):
    kind: ClassVar[str] = "hand_started"
    hand_number: int
    seed: int | None
    button: int
    small_blind_seat: int
    big_blind_seat: int
    small_blind: int
    big_blind: int
    names: tuple[str, ...]
    stacks: tuple[int, ...]  # stacks before blinds, indexed by seat
    dealt_in: tuple[int, ...]  # seats playing this hand


@dataclass(frozen=True, slots=True)
class BlindPosted(Event):
    kind: ClassVar[str] = "blind_posted"
    seat: int
    blind: str  # "small" or "big"
    amount: int  # may be short of the blind if the player is all-in


@dataclass(frozen=True, slots=True)
class HoleCardsDealt(Event):
    kind: ClassVar[str] = "hole_cards_dealt"
    seat: int
    cards: tuple[Card, ...]

    def visible_to(self, seat: int | None) -> bool:
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class StreetDealt(Event):
    kind: ClassVar[str] = "street_dealt"
    street: Street
    cards: tuple[Card, ...]  # newly dealt cards
    board: tuple[Card, ...]  # full board after dealing


@dataclass(frozen=True, slots=True)
class PlayerActed(Event):
    kind: ClassVar[str] = "player_acted"
    seat: int
    street: Street
    action: ActionType
    added: int  # chips moved from stack into the pot by this action
    street_total: int  # player's total wager on this street afterwards
    all_in: bool
    pot: int  # total pot after the action


@dataclass(frozen=True, slots=True)
class UncalledBetReturned(Event):
    kind: ClassVar[str] = "uncalled_bet_returned"
    seat: int
    amount: int


@dataclass(frozen=True, slots=True)
class ShowdownRevealed(Event):
    kind: ClassVar[str] = "showdown_revealed"
    seat: int
    cards: tuple[Card, ...]
    hand_value: int
    description: str


@dataclass(frozen=True, slots=True)
class PotAwarded(Event):
    kind: ClassVar[str] = "pot_awarded"
    pot_index: int  # 0 = main pot, 1+ = side pots
    amount: int
    winners: tuple[int, ...]
    shares: tuple[int, ...]  # chips won by each winner, same order
    description: str  # winning hand, or "uncontested"


@dataclass(frozen=True, slots=True)
class HandEnded(Event):
    kind: ClassVar[str] = "hand_ended"
    hand_number: int
    stacks: tuple[int, ...]
    net: tuple[int, ...]  # chip change per seat this hand


# --- Events produced outside the engine (by whatever drives the bots) -------


@dataclass(frozen=True, slots=True)
class ActionCorrected(Event):
    kind: ClassVar[str] = "action_corrected"
    seat: int
    requested: str
    applied: str
    reason: str


@dataclass(frozen=True, slots=True)
class BotReasoning(Event):
    kind: ClassVar[str] = "bot_reasoning"
    seat: int
    text: str

    def visible_to(self, seat: int | None) -> bool:
        # Reasoning can mention the bot's own cards, so opponents must not see it.
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class TableTalk(Event):
    kind: ClassVar[str] = "table_talk"
    seat: int
    text: str

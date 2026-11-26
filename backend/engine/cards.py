"""Cards and a seeded deck.

A :class:`Card` is an ``int`` in ``0..51`` encoded as ``rank_index * 4 + suit``,
where ``rank_index`` is 0 for a Two up to 12 for an Ace. Subclassing ``int``
means cards can index the evaluator's lookup tables directly (no conversion in
hot loops) while still printing nicely as ``"As"`` or ``"Td"``.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from enum import IntEnum
from typing import Final

RANK_CHARS: Final = "23456789TJQKA"
SUIT_CHARS: Final = "cdhs"
_SUIT_SYMBOLS: Final = "♣♦♥♠"


class Rank(IntEnum):
    """Card rank; the value is the conventional pip value (Ace high = 14)."""

    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5
    SIX = 6
    SEVEN = 7
    EIGHT = 8
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14

    @property
    def char(self) -> str:
        return RANK_CHARS[self - 2]


class Suit(IntEnum):
    CLUBS = 0
    DIAMONDS = 1
    HEARTS = 2
    SPADES = 3

    @property
    def char(self) -> str:
        return SUIT_CHARS[self]

    @property
    def symbol(self) -> str:
        return _SUIT_SYMBOLS[self]


class Card(int):
    """An immutable playing card. ``Card(0)`` is the 2c, ``Card(51)`` is the As."""

    __slots__ = ()

    def __new__(cls, index: int) -> Card:
        if not 0 <= index < 52:
            raise ValueError(f"card index must be in 0..51, got {index}")
        return _ALL_CARDS[index]

    @classmethod
    def of(cls, rank: Rank, suit: Suit) -> Card:
        return _ALL_CARDS[(rank - 2) * 4 + suit]

    @classmethod
    def from_str(cls, text: str) -> Card:
        """Parse a two-character card such as ``"As"``, ``"td"`` or ``"9H"``."""
        if len(text) != 2:
            raise ValueError(f"invalid card {text!r}")
        rank_index = RANK_CHARS.find(text[0].upper())
        suit = SUIT_CHARS.find(text[1].lower())
        if rank_index < 0 or suit < 0:
            raise ValueError(f"invalid card {text!r}")
        return _ALL_CARDS[rank_index * 4 + suit]

    @property
    def rank(self) -> Rank:
        return Rank(self // 4 + 2)

    @property
    def suit(self) -> Suit:
        return Suit(self % 4)

    @property
    def pretty(self) -> str:
        """Human-friendly form with a suit symbol, e.g. ``"A♠"``."""
        return f"{self.rank.char}{self.suit.symbol}"

    def __str__(self) -> str:
        return f"{RANK_CHARS[self // 4]}{SUIT_CHARS[self % 4]}"

    def __repr__(self) -> str:
        return f"Card('{self}')"


_ALL_CARDS: Final[tuple[Card, ...]] = tuple(int.__new__(Card, i) for i in range(52))
FULL_DECK: Final[tuple[Card, ...]] = _ALL_CARDS


def parse_cards(text: str) -> tuple[Card, ...]:
    """Parse a run of cards such as ``"AsKd"`` or ``"As Kd Qh"`` (spaces optional)."""
    compact = "".join(text.split())
    if len(compact) % 2:
        raise ValueError(f"cannot parse cards from {text!r}")
    return tuple(Card.from_str(compact[i : i + 2]) for i in range(0, len(compact), 2))


def format_cards(cards: Iterable[Card]) -> str:
    return " ".join(str(card) for card in cards)


class Deck:
    """A deck dealt from the top. Shuffling uses a private, seeded RNG so that
    the same seed always yields the same order (on any machine)."""

    __slots__ = ("_cards", "_position")

    def __init__(self, cards: Sequence[Card]) -> None:
        if len(set(cards)) != len(cards):
            raise ValueError("deck contains duplicate cards")
        self._cards: tuple[Card, ...] = tuple(cards)
        self._position = 0

    @classmethod
    def shuffled(cls, seed: int | None) -> Deck:
        cards = list(FULL_DECK)
        random.Random(seed).shuffle(cards)
        return cls(cards)

    @classmethod
    def stacked(cls, top: Sequence[Card]) -> Deck:
        """A deck with ``top`` dealt first, followed by every other card in index order.

        Used by tests and replays to set up exact scenarios.
        """
        top_set = set(top)
        rest = [card for card in FULL_DECK if card not in top_set]
        return cls([*top, *rest])

    @property
    def remaining(self) -> int:
        return len(self._cards) - self._position

    def deal(self, count: int = 1) -> tuple[Card, ...]:
        if count > self.remaining:
            raise ValueError(f"cannot deal {count} cards; only {self.remaining} left")
        start = self._position
        self._position += count
        return self._cards[start : self._position]

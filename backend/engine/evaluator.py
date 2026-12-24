"""Fast 5-to-7 card poker hand evaluator.

``evaluate(cards)`` returns an ``int`` *hand value*: a higher value is a
stronger hand and equal values tie. The value packs the category in the top
bits and up to five tie-breaking ranks (most significant first) in 4-bit
nibbles below it::

    value = category << 20 | r1 << 16 | r2 << 12 | r3 << 8 | r4 << 4 | r5

How it stays fast without evaluating all 21 five-card subsets of 7 cards:

* **Flushes.** Each card contributes ``1 << (4 * suit)`` to a suit counter, so
  each 4-bit nibble holds the count for one suit. Adding 3 to every nibble sets
  that nibble's top bit exactly when its count is at least 5. That gives a
  branch-free flush test. If there is a flush, we OR the flush suit's ranks into
  a 13-bit mask and look the value up in an 8192-entry table that knows about
  straight flushes.
* **Everything else** depends only on the multiset of ranks. Each card adds
  ``5 ** rank_index`` to a key. A rank appears at most 4 times, so the base-5
  digits never carry and the key identifies the multiset uniquely. The value for
  each key is computed once and memoised; there are only 49,205 distinct
  7-card rank multisets.

Checking flushes first is safe. With 7 or fewer cards, a flush cannot coexist
with quads or a full house. Quads need four different suits and a full house
needs at least three, which leaves at most four cards of any one suit.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import IntEnum
from itertools import combinations
from typing import Final

from backend.engine.cards import Card


class HandCategory(IntEnum):
    HIGH_CARD = 0
    PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


_CATEGORY_SHIFT: Final = 20
_RANK_COUNT: Final = 13

_RANK_KEY: Final = tuple(5 ** (i // 4) for i in range(52))
_SUIT_KEY: Final = tuple(1 << (4 * (i % 4)) for i in range(52))
_RANK_BIT: Final = tuple(1 << (i // 4) for i in range(52))
_FLUSH_TEST_ADD: Final = 0x3333
_FLUSH_TEST_MASK: Final = 0x8888
_FLUSH_SUIT: Final = {0x8: 0, 0x80: 1, 0x800: 2, 0x8000: 3}

# A-2-3-4-5 ("the wheel"): the Ace plays low and the straight is Five-high.
_WHEEL_MASK: Final = (1 << 12) | 0b1111


def _pack(category: HandCategory, ranks: Sequence[int]) -> int:
    value = int(category)
    for i in range(5):
        value = (value << 4) | (ranks[i] if i < len(ranks) else 0)
    return value


def _straight_high(mask: int) -> int:
    """Pip value of the highest straight's top card in a 13-bit rank mask, else 0."""
    for top in range(12, 3, -1):
        window = 0b11111 << (top - 4)
        if mask & window == window:
            return top + 2
    return 5 if mask & _WHEEL_MASK == _WHEEL_MASK else 0


def _ranks_desc(mask: int) -> list[int]:
    return [i + 2 for i in range(12, -1, -1) if mask >> i & 1]


def _flush_value(mask: int) -> int:
    if mask.bit_count() < 5:
        return 0
    high = _straight_high(mask)
    if high:
        return _pack(HandCategory.STRAIGHT_FLUSH, [high])
    return _pack(HandCategory.FLUSH, _ranks_desc(mask)[:5])


_STRAIGHT_HIGH: Final = tuple(_straight_high(m) for m in range(1 << _RANK_COUNT))
_FLUSH_VALUES: Final = tuple(_flush_value(m) for m in range(1 << _RANK_COUNT))
_NON_FLUSH_CACHE: dict[int, int] = {}


def _evaluate_rank_key(rank_key: int) -> int:
    """Value of the best non-flush hand for a base-5 rank-multiset key."""
    counts = []
    for _ in range(_RANK_COUNT):
        rank_key, count = divmod(rank_key, 5)
        counts.append(count)

    quads: list[int] = []
    trips: list[int] = []
    pairs: list[int] = []
    singles: list[int] = []
    mask = 0
    groups = {4: quads, 3: trips, 2: pairs, 1: singles}
    for index in range(12, -1, -1):
        count = counts[index]
        if count:
            mask |= 1 << index
            groups[count].append(index + 2)

    if quads:
        kicker = max(trips + pairs + singles + quads[1:])
        return _pack(HandCategory.FOUR_OF_A_KIND, [quads[0], kicker])
    if trips and (len(trips) > 1 or pairs):
        # With two sets of trips, the lower set plays as the pair.
        return _pack(HandCategory.FULL_HOUSE, [trips[0], max(trips[1:] + pairs)])
    high = _STRAIGHT_HIGH[mask]
    if high:
        return _pack(HandCategory.STRAIGHT, [high])
    if trips:
        return _pack(HandCategory.THREE_OF_A_KIND, [trips[0], *singles[:2]])
    if len(pairs) >= 2:
        # A third pair can still supply the kicker.
        kicker = max(pairs[2:] + singles)
        return _pack(HandCategory.TWO_PAIR, [pairs[0], pairs[1], kicker])
    if pairs:
        return _pack(HandCategory.PAIR, [pairs[0], *singles[:3]])
    return _pack(HandCategory.HIGH_CARD, singles[:5])


def evaluate(cards: Sequence[int]) -> int:
    """Return the value of the best 5-card hand among 5 to 7 cards.

    Accepts :class:`Card` objects or raw card indices. Higher is better.
    """
    rank_key = 0
    suit_key = 0
    for card in cards:
        rank_key += _RANK_KEY[card]
        suit_key += _SUIT_KEY[card]

    flush_bits = (suit_key + _FLUSH_TEST_ADD) & _FLUSH_TEST_MASK
    if flush_bits:
        suit = _FLUSH_SUIT[flush_bits]
        mask = 0
        for card in cards:
            if card & 3 == suit:
                mask |= _RANK_BIT[card]
        return _FLUSH_VALUES[mask]

    value = _NON_FLUSH_CACHE.get(rank_key)
    if value is None:
        value = _evaluate_rank_key(rank_key)
        _NON_FLUSH_CACHE[rank_key] = value
    return value


def best_five(cards: Sequence[Card]) -> tuple[Card, ...]:
    """The five cards that make the best hand, in the order they were given.

    Brute force over the (at most 21) five-card subsets; meant for showdown
    display, not hot loops. Ties between equal subsets keep the first one.
    """
    target = evaluate(cards)
    for combo in combinations(cards, 5):
        if evaluate(combo) == target:
            return combo
    raise AssertionError("unreachable: some 5-card subset has the best value")


def evaluate_hand(cards: Sequence[Card]) -> int:
    """Like :func:`evaluate`, but validates the input (5-7 distinct cards)."""
    if not 5 <= len(cards) <= 7:
        raise ValueError(f"need 5 to 7 cards, got {len(cards)}")
    if len(set(cards)) != len(cards):
        raise ValueError("duplicate cards")
    return evaluate(cards)


def category_of(value: int) -> HandCategory:
    return HandCategory(value >> _CATEGORY_SHIFT)


def ranks_of(value: int) -> tuple[int, ...]:
    """The tie-break ranks packed into a hand value (pip values, padding removed)."""
    nibbles = [(value >> shift) & 0xF for shift in (16, 12, 8, 4, 0)]
    return tuple(r for r in nibbles if r)


_RANK_NAMES: Final = {
    2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight",
    9: "Nine", 10: "Ten", 11: "Jack", 12: "Queen", 13: "King", 14: "Ace",
}  # fmt: skip


def _plural(rank: int) -> str:
    return "Sixes" if rank == 6 else f"{_RANK_NAMES[rank]}s"


def describe(value: int) -> str:
    """Human-readable description, e.g. ``"Full House, Kings full of Fours"``."""
    category = category_of(value)
    ranks = ranks_of(value)
    top = ranks[0]
    match category:
        case HandCategory.STRAIGHT_FLUSH:
            return "Royal Flush" if top == 14 else f"Straight Flush, {_RANK_NAMES[top]} high"
        case HandCategory.FOUR_OF_A_KIND:
            return f"Four of a Kind, {_plural(top)}"
        case HandCategory.FULL_HOUSE:
            return f"Full House, {_plural(top)} full of {_plural(ranks[1])}"
        case HandCategory.FLUSH:
            return f"Flush, {_RANK_NAMES[top]} high"
        case HandCategory.STRAIGHT:
            return f"Straight, {_RANK_NAMES[top]} high"
        case HandCategory.THREE_OF_A_KIND:
            return f"Three of a Kind, {_plural(top)}"
        case HandCategory.TWO_PAIR:
            return f"Two Pair, {_plural(top)} and {_plural(ranks[1])}"
        case HandCategory.PAIR:
            return f"Pair of {_plural(top)}"
        case HandCategory.HIGH_CARD:
            return f"High Card, {_RANK_NAMES[top]}"

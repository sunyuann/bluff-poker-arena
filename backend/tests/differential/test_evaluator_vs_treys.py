"""Differential test: our hand evaluator against the ``treys`` library.

``treys`` is an independent, widely used implementation with its own lookup
tables. Agreement with it is stronger evidence than agreement with our own
brute-force reference, because both could share a conceptual mistake. The
library is a dev-only dependency and is imported only from tests.

The check is about *ordering*, which is what matters for showdowns:

* every hand that treys scores identically must score identically here, and
* the two scales must order every pair of hands the same way.

For a random 7-card hand, treys' hand class (flush, two pair, ...) must also
match ours.
"""

import random
from itertools import pairwise

import pytest
from treys import Card as TreysCard
from treys import Evaluator as TreysEvaluator

from backend.engine.cards import FULL_DECK, parse_cards
from backend.engine.evaluator import HandCategory, category_of, evaluate

_TREYS = TreysEvaluator()
# Our card index -> treys card int, built once. Both use the same "As" notation.
_TO_TREYS: tuple[int, ...] = tuple(TreysCard.new(str(card)) for card in FULL_DECK)

_TREYS_CLASS_TO_CATEGORY: dict[str, HandCategory] = {
    "Royal Flush": HandCategory.STRAIGHT_FLUSH,
    "Straight Flush": HandCategory.STRAIGHT_FLUSH,
    "Four of a Kind": HandCategory.FOUR_OF_A_KIND,
    "Full House": HandCategory.FULL_HOUSE,
    "Flush": HandCategory.FLUSH,
    "Straight": HandCategory.STRAIGHT,
    "Three of a Kind": HandCategory.THREE_OF_A_KIND,
    "Two Pair": HandCategory.TWO_PAIR,
    "Pair": HandCategory.PAIR,
    "High Card": HandCategory.HIGH_CARD,
}


def _treys_rank(cards: list[int]) -> int:
    """treys rank for 7 cards: 2 hole cards + 5 board cards. Lower is stronger."""
    board = [_TO_TREYS[c] for c in cards[2:]]
    hand = [_TO_TREYS[c] for c in cards[:2]]
    return int(_TREYS.evaluate(board, hand))  # treys is untyped; this is a plain int


def _treys_category(rank: int) -> HandCategory:
    return _TREYS_CLASS_TO_CATEGORY[_TREYS.class_to_string(_TREYS.get_rank_class(rank))]


def check_agreement_with_treys(num_hands: int, seed: int) -> None:
    rng = random.Random(seed)
    our_value_for_treys_rank: dict[int, int] = {}
    for _ in range(num_hands):
        cards = rng.sample(range(52), 7)
        treys_rank = _treys_rank(cards)
        our_value = evaluate(cards)

        # Same treys rank must mean same strength here (no two different scores merged).
        expected = our_value_for_treys_rank.setdefault(treys_rank, our_value)
        assert expected == our_value, (
            f"treys ties {cards} at rank {treys_rank}, but we score {our_value} vs {expected}"
        )
        assert category_of(our_value) == _treys_category(treys_rank), (
            f"category mismatch on {[str(FULL_DECK[c]) for c in cards]}"
        )

    # Ordering across all hands seen: as treys rank increases (weaker hand),
    # our value must strictly decrease. This also means no two distinct
    # strengths share a value.
    values_by_strength = [value for _, value in sorted(our_value_for_treys_rank.items())]
    for stronger, weaker in pairwise(values_by_strength):
        assert stronger > weaker, "our ordering disagrees with treys"


def test_evaluator_agrees_with_treys_fast() -> None:
    check_agreement_with_treys(num_hands=20_000, seed=1)


@pytest.mark.slow
def test_evaluator_agrees_with_treys_on_one_million_hands() -> None:
    check_agreement_with_treys(num_hands=1_000_000, seed=2024)


def test_known_hands_match_treys_exactly() -> None:
    """Hand-picked boundary cases, compared directly with treys."""
    cases = [
        ("Ah Kh", "Qh Jh Th 2c 3d"),  # royal flush vs. straight flush boundary
        ("9h 8h", "7h 6h 5h 2c 3d"),  # straight flush
        ("Ac 2d", "3h 4s 5c 9d Jh"),  # wheel straight
        ("Kc Kd", "Kh 2s 2c 9d 7h"),  # full house
        ("2c 3c", "4c 5c 9c Kd Qh"),  # flush
        ("Ac Ad", "Kh 2s 2c 9d 7h"),  # two pair
    ]
    for hole, board in cases:
        cards = [int(card) for card in parse_cards(f"{hole} {board}")]
        assert category_of(evaluate(cards)) == _treys_category(_treys_rank(cards)), (hole, board)

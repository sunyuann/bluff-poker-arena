"""Simple, explainable hand-strength heuristics shared by rule-based bots."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

from backend.engine.cards import Card
from backend.engine.evaluator import HandCategory, category_of, describe, evaluate

_CHEN_HIGH_CARD = {14: 10.0, 13: 8.0, 12: 7.0, 11: 6.0}


def chen_score(hole: Sequence[Card]) -> int:
    """Bill Chen's preflop formula: a quick 2-card strength score from -1 to 20.

    1. Score the higher card: A=10, K=8, Q=7, J=6, and half the pip value for
       10 down to 2.
    2. Pairs double that score (minimum 5).
    3. Suited cards get +2.
    4. Subtract for gaps between the ranks: 1 gap -1, 2 gaps -2, 3 gaps -4,
       4 or more -5.
    5. Add 1 for connectors or one-gappers below a Queen (straight potential).
    6. Round half-points up.

    Examples: AA=20, AKs=12, 72o=-1.
    """
    high, low = sorted((int(hole[0].rank), int(hole[1].rank)), reverse=True)
    score = _CHEN_HIGH_CARD.get(high, high / 2)
    if high == low:
        return math.ceil(max(score * 2, 5))
    if hole[0].suit == hole[1].suit:
        score += 2
    gap = high - low - 1
    score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
    if gap <= 1 and high < 12:
        score += 1
    return math.ceil(score)


class MadeHand(IntEnum):
    """Coarse postflop strength buckets, from the player's point of view."""

    NOTHING = 0
    WEAK_PAIR = 1  # a pair below top pair, or a pair the board gave everyone
    TOP_PAIR = 2  # top pair or an overpair
    STRONG = 3  # two pair or better that actually uses the hole cards


@dataclass(frozen=True, slots=True)
class PostflopRead:
    bucket: MadeHand
    category: HandCategory
    description: str


def read_postflop(hole: Sequence[Card], board: Sequence[Card]) -> PostflopRead:
    """Classify a made hand. Draws are ignored on purpose: this is a simple bot."""
    value = evaluate((*hole, *board))
    category = category_of(value)
    description = describe(value)
    board_category = _board_category(board)

    # Two pair only counts as strong when both pairs use our cards (unpaired board).
    strong = category >= HandCategory.THREE_OF_A_KIND or (
        category == HandCategory.TWO_PAIR and board_category == HandCategory.HIGH_CARD
    )
    if strong and category > board_category:
        return PostflopRead(MadeHand.STRONG, category, description)

    counts = Counter(int(c.rank) for c in (*hole, *board))
    our_pairs = [rank for rank in {int(c.rank) for c in hole} if counts[rank] >= 2]
    if our_pairs:
        is_top = max(our_pairs) >= max(c.rank for c in board)
        bucket = MadeHand.TOP_PAIR if is_top else MadeHand.WEAK_PAIR
        return PostflopRead(bucket, category, description)
    return PostflopRead(MadeHand.NOTHING, category, description)


def _board_category(board: Sequence[Card]) -> HandCategory:
    """Category the board makes on its own, ignoring hole cards."""
    if len(board) >= 5:
        return category_of(evaluate(board))
    counts = sorted(Counter(c.rank for c in board).values(), reverse=True)
    if counts[0] == 4:
        return HandCategory.FOUR_OF_A_KIND
    if counts[0] == 3:
        return HandCategory.THREE_OF_A_KIND
    if counts[0] == 2:
        return HandCategory.TWO_PAIR if len(counts) > 1 and counts[1] == 2 else HandCategory.PAIR
    return HandCategory.HIGH_CARD

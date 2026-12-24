"""Hand evaluator tests.

Besides hand-picked cases, the evaluator is checked against a deliberately
naive reference implementation (classify every 5-card subset) and against the
textbook frequencies of all 2,598,960 five-card hands.
"""

import random
from collections import Counter
from collections.abc import Sequence
from itertools import combinations

import pytest

from backend.engine.cards import FULL_DECK, Card, parse_cards
from backend.engine.evaluator import (
    HandCategory,
    best_five,
    category_of,
    describe,
    evaluate,
    evaluate_hand,
    ranks_of,
)

H = HandCategory


def value(text: str) -> int:
    return evaluate(parse_cards(text))


# --------------------------------------------------------------- reference


def reference_five(cards: Sequence[Card]) -> tuple[int, tuple[int, ...]]:
    """Slow, obviously-correct 5-card classifier: (category, tie-break ranks)."""
    ranks = sorted((int(c.rank) for c in cards), reverse=True)
    counts = Counter(ranks)
    # Order ranks by (multiplicity, rank): e.g. full house KKK44 -> (13, 4).
    grouped = tuple(
        r for r, _ in sorted(counts.items(), key=lambda rc: (rc[1], rc[0]), reverse=True)
    )
    shape = sorted(counts.values(), reverse=True)
    is_flush = len({c.suit for c in cards}) == 1
    straight_high = 0
    if len(counts) == 5:
        if ranks[0] - ranks[4] == 4:
            straight_high = ranks[0]
        elif ranks == [14, 5, 4, 3, 2]:
            straight_high = 5

    if straight_high and is_flush:
        return H.STRAIGHT_FLUSH, (straight_high,)
    if shape == [4, 1]:
        return H.FOUR_OF_A_KIND, grouped
    if shape == [3, 2]:
        return H.FULL_HOUSE, grouped
    if is_flush:
        return H.FLUSH, tuple(ranks)
    if straight_high:
        return H.STRAIGHT, (straight_high,)
    if shape == [3, 1, 1]:
        return H.THREE_OF_A_KIND, grouped
    if shape == [2, 2, 1]:
        return H.TWO_PAIR, grouped
    if shape == [2, 1, 1, 1]:
        return H.PAIR, grouped
    return H.HIGH_CARD, tuple(ranks)


def reference_best(cards: Sequence[Card]) -> tuple[int, tuple[int, ...]]:
    return max(reference_five(combo) for combo in combinations(cards, 5))


def decoded(v: int) -> tuple[int, tuple[int, ...]]:
    return category_of(v), ranks_of(v)


@pytest.mark.parametrize("size", [5, 6, 7])
def test_matches_reference_on_random_hands(size: int) -> None:
    rng = random.Random(size)
    for _ in range(3000):
        cards = rng.sample(FULL_DECK, size)
        assert decoded(evaluate(cards)) == reference_best(cards), cards


def test_ordering_matches_reference_on_random_pairs() -> None:
    rng = random.Random(99)
    for _ in range(3000):
        a, b = rng.sample(FULL_DECK, 7), rng.sample(FULL_DECK, 7)
        ref_a, ref_b = reference_best(a), reference_best(b)
        va, vb = evaluate(a), evaluate(b)
        assert (va > vb) == (ref_a > ref_b)
        assert (va == vb) == (ref_a == ref_b)


@pytest.mark.slow
def test_all_five_card_hands_have_textbook_frequencies() -> None:
    counts: Counter[HandCategory] = Counter()
    distinct: set[int] = set()
    for combo in combinations(range(52), 5):
        v = evaluate(combo)
        counts[category_of(v)] += 1
        distinct.add(v)
    assert counts == {
        H.STRAIGHT_FLUSH: 40,
        H.FOUR_OF_A_KIND: 624,
        H.FULL_HOUSE: 3744,
        H.FLUSH: 5108,
        H.STRAIGHT: 10200,
        H.THREE_OF_A_KIND: 54912,
        H.TWO_PAIR: 123552,
        H.PAIR: 1098240,
        H.HIGH_CARD: 1302540,
    }
    # There are exactly 7462 distinct 5-card hand strengths.
    assert len(distinct) == 7462


# ------------------------------------------------------------ every rank


@pytest.mark.parametrize(
    ("cards", "category", "text"),
    [
        ("As Ks Qs Js Ts 2c 3d", H.STRAIGHT_FLUSH, "Royal Flush"),
        ("9h 8h 7h 6h 5h Ah Kh", H.STRAIGHT_FLUSH, "Straight Flush, Nine high"),
        ("Ad 2d 3d 4d 5d Kc Qc", H.STRAIGHT_FLUSH, "Straight Flush, Five high"),
        ("Kc Kd Kh Ks 2c 3d 4h", H.FOUR_OF_A_KIND, "Four of a Kind, Kings"),
        ("Kc Kd Kh 4s 4c 3d 2h", H.FULL_HOUSE, "Full House, Kings full of Fours"),
        ("Ah 9h 7h 4h 2h Kc Qd", H.FLUSH, "Flush, Ace high"),
        ("Tc 9d 8h 7s 6c 2d 2h", H.STRAIGHT, "Straight, Ten high"),
        ("Ac 2d 3h 4s 5c 9d Jh", H.STRAIGHT, "Straight, Five high"),
        ("7c 7d 7h Ks 2c 3d 9h", H.THREE_OF_A_KIND, "Three of a Kind, Sevens"),
        ("Ac Ad 8h 8s 2c 3d 9h", H.TWO_PAIR, "Two Pair, Aces and Eights"),
        ("6c 6d 8h Ks 2c 3d 9h", H.PAIR, "Pair of Sixes"),
        ("Ac Jd 8h 6s 2c 3d 9h", H.HIGH_CARD, "High Card, Ace"),
    ],
)
def test_categories_and_descriptions(cards: str, category: HandCategory, text: str) -> None:
    v = value(cards)
    assert category_of(v) is category
    assert describe(v) == text


def test_category_order() -> None:
    hands = [
        "Ac Jd 8h 6s 2c",  # high card
        "2c 2d 8h 6s 3c",  # pair
        "2c 2d 3h 3s 4c",  # two pair
        "2c 2d 2h 4s 5c",  # trips
        "Ac 2d 3h 4s 5c",  # wheel (lowest straight)
        "2h 3h 4h 5h 7h",  # lowest flush
        "2c 2d 2h 3s 3c",  # lowest full house
        "2c 2d 2h 2s 3c",  # lowest quads
        "Ah 2h 3h 4h 5h",  # steel wheel (lowest straight flush)
    ]
    values = [value(h) for h in hands]
    assert values == sorted(values)
    assert len(set(values)) == len(values)


# ------------------------------------------------------- tricky details


def test_wheel_loses_to_six_high_straight() -> None:
    assert value("Ac 2d 3h 4s 5c") < value("2c 3d 4h 5s 6c")


def test_ace_does_not_wrap_around() -> None:
    # Q-K-A-2-3 is not a straight.
    assert category_of(value("Qc Kd Ah 2s 3c")) is H.HIGH_CARD


def test_flush_uses_best_five_of_six_suited() -> None:
    v = value("Ah Kh 9h 7h 4h 2h 3c")
    assert ranks_of(v) == (14, 13, 9, 7, 4)


def test_straight_flush_beats_bigger_plain_straight() -> None:
    # A Ten-high straight and a Nine-high straight flush are both present.
    v = value("5h 6h 7h 8h 9h Tc 4d")
    assert category_of(v) is H.STRAIGHT_FLUSH
    assert ranks_of(v) == (9,)


def test_two_trips_make_full_house_with_higher_trips_on_top() -> None:
    v = value("9c 9d 9h 4s 4c 4d Ah")
    assert category_of(v) is H.FULL_HOUSE
    assert ranks_of(v) == (9, 4)


def test_three_pairs_kicker_can_come_from_lowest_pair() -> None:
    v = value("Kc Kd Qh Qs 9c 9d 2h")
    assert ranks_of(v) == (13, 12, 9)


def test_quads_kicker_is_best_remaining_card() -> None:
    v = value("7c 7d 7h 7s Kc Kd 2h")
    assert ranks_of(v) == (7, 13)


@pytest.mark.parametrize(
    ("winner", "loser"),
    [
        ("Ac Ad Kh 9s 4c", "Ah As Qh Js Tc"),  # pair kicker
        ("Ac Ad Kh Ks 4c", "Ah As Kd Kc 3c"),  # two pair kicker
        ("Ah Kh 9h 7h 4h", "Ad Kd 9d 7d 3d"),  # fifth flush card
        ("Ac Kd Qh Js 9c", "Ah Kh Qd Jc 8s"),  # fifth high card
        ("Kc Kd Kh 2s 2c", "Qc Qd Qh As Ac"),  # full house: trips rank first
    ],
)
def test_kickers(winner: str, loser: str) -> None:
    assert value(winner) > value(loser)


def test_identical_strength_ties() -> None:
    assert value("Ac Kd Qh Js 9c") == value("Ad Kh Qs Jc 9d")
    # Board plays for both players: the hole cards do not improve a board straight.
    board = "5c 6d 7h 8s 9c"
    assert value(f"{board} 2c 2d") == value(f"{board} 3h 4s")


@pytest.mark.parametrize(
    ("seven", "five"),
    [
        ("Ah Kh 2h 7h 9h Qc Qd", "Ah Kh 2h 7h 9h"),  # flush beats the pair of queens
        ("Kc Kd 4h Ks 4c 9d 2s", "Kc Kd 4h Ks 4c"),  # full house drops the junk
        ("2c 3d 5c 6d 7h 8s 9c", "5c 6d 7h 8s 9c"),  # board straight plays
        ("Ac 2d 3h 4s 5c Kd Qh", "Ac 2d 3h 4s 5c"),  # wheel uses the ace low
        ("7c 7d 7h 7s Kc Kd 2h", "7c 7d 7h 7s Kc"),  # quads keep the top kicker
    ],
)
def test_best_five_picks_the_cards_that_make_the_hand(seven: str, five: str) -> None:
    cards = parse_cards(seven)
    best = best_five(cards)
    assert set(best) == set(parse_cards(five))
    assert evaluate(best) == evaluate(cards)


def test_best_five_matches_evaluate_on_random_hands() -> None:
    rng = random.Random(7)
    for _ in range(300):
        cards = rng.sample(FULL_DECK, 7)
        best = best_five(cards)
        assert len(best) == 5
        assert set(best) <= set(cards)
        assert evaluate(best) == evaluate(cards)


def test_evaluate_hand_validates_input() -> None:
    with pytest.raises(ValueError, match="5 to 7"):
        evaluate_hand(parse_cards("As Ks Qs Js"))
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_hand(parse_cards("As As Qs Js Ts"))

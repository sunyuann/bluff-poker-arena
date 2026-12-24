"""The narrator: a nature-documentary voice over the table.

Reads the public board ("Three hearts. Somebody's dreaming of a flush."), calls
all-ins and showdowns, and notices feuds. Everything here is built from public
information: board cards, chip amounts, and hands that were shown down.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Sequence

from backend.engine.cards import Card, Rank, Suit
from backend.engine.observation import Street

_SUIT_NAMES = {
    Suit.CLUBS: "clubs",
    Suit.DIAMONDS: "diamonds",
    Suit.HEARTS: "hearts",
    Suit.SPADES: "spades",
}
_RANK_PLURAL = {
    Rank.TWO: "twos",
    Rank.THREE: "threes",
    Rank.FOUR: "fours",
    Rank.FIVE: "fives",
    Rank.SIX: "sixes",
    Rank.SEVEN: "sevens",
    Rank.EIGHT: "eights",
    Rank.NINE: "nines",
    Rank.TEN: "tens",
    Rank.JACK: "jacks",
    Rank.QUEEN: "queens",
    Rank.KING: "kings",
    Rank.ACE: "aces",
}


def _cards(board: Sequence[Card]) -> str:
    return " ".join(c.pretty for c in board)


def _chips(amount: int) -> str:
    return f"{amount:,}"


def read_flop(board: Sequence[Card], rng: random.Random) -> str:
    """One line about the flop's texture."""
    shown = _cards(board)
    suits = Counter(c.suit for c in board)
    ranks = Counter(c.rank for c in board)
    top_suit, suited = suits.most_common(1)[0]
    top_rank, paired = ranks.most_common(1)[0]
    values = sorted({int(c.rank) for c in board})
    if paired == 3:
        return f"{shown}. Three {_RANK_PLURAL[top_rank]}! Nobody believes anybody now."
    if suited == 3:
        return rng.choice(
            (
                f"{shown}. Three {_SUIT_NAMES[top_suit]}. Somebody's dreaming of a flush.",
                f"{shown}. All {_SUIT_NAMES[top_suit]}. The flush hunters stir.",
            )
        )
    if paired == 2:
        return f"{shown}. A paired flop. Trips could be lurking in the long grass."
    if len(values) == 3 and values[-1] - values[0] <= 4:
        return f"{shown}. Connected. Straight draws everywhere you look."
    if Rank.ACE in ranks:
        return f"{shown}. An ace. Suddenly everyone loves their hand."
    if max(values) <= 8:
        return f"{shown}. A scrappy little flop. Perfect for the brave."
    return rng.choice(
        (
            f"{shown}. The herd considers its options.",
            f"{shown}. A quiet flop. Ears twitch around the table.",
        )
    )


def read_card(street: Street, board: Sequence[Card], pot: int, rng: random.Random) -> str:
    """One line about the turn or river card."""
    card = board[-1]
    before = board[:-1]
    label = "The turn" if street is Street.TURN else "The river"
    suits = Counter(c.suit for c in board)
    if suits[card.suit] >= 4:
        return (
            f"{label}: {card.pretty}. Four {_SUIT_NAMES[card.suit]} now. Somebody went very quiet."
        )
    if suits[card.suit] == 3 and sum(c.suit == card.suit for c in before) == 2:
        return f"{label}: {card.pretty}. The flush just arrived. Or did it?"
    if any(c.rank == card.rank for c in before):
        return f"{label}: {card.pretty} pairs the board. Nervous glances all round."
    if card.rank >= Rank.QUEEN and card.rank > max(c.rank for c in before):
        return f"{label}: {card.pretty}. An overcard. Feathers ruffled."
    if street is Street.RIVER:
        return rng.choice(
            (
                f"The river: {card.pretty}. {_chips(pot)} in the middle. The moment of truth.",
                f"The river: {card.pretty}. Last card. Somebody's about to be very sad.",
            )
        )
    return rng.choice(
        (
            f"The turn: {card.pretty}. The plot thickens.",
            f"The turn: {card.pretty}. {_chips(pot)} at stake now.",
        )
    )


def all_in_line(name: str, amount: int, rng: random.Random) -> str:
    return rng.choice(
        (
            f"And {name} shoves {_chips(amount)}. Nature is brutal.",
            f"{name} is all in for {_chips(amount)}. The watering hole goes silent.",
            f"{name} pushes the lot. {_chips(amount)}. Every ear at the table swivels.",
        )
    )


def hand_phrase(description: str) -> str:
    """ "Flush, Ace high" -> "a flush, ace high"; "High Card, Ace" -> "just ace high"."""
    text = description.lower()
    if text.startswith("high card, "):
        return f"just {text.removeprefix('high card, ')} high"
    if text.startswith(("pair", "flush", "straight", "full house", "royal")):
        return f"a {text}"
    return text


def showdown_line(name: str, amount: int, description: str, rng: random.Random) -> str:
    hand = hand_phrase(description)
    return rng.choice(
        (
            f"{name} drags {_chips(amount)} with {hand}.",
            f"Survival of the fittest: {name} takes {_chips(amount)} with {hand}.",
            f"And it's {name}, with {hand}. {_chips(amount)} changes paws.",
        )
    )


def uncontested_line(name: str, amount: int, rng: random.Random) -> str:
    return rng.choice(
        (
            f"{name} takes {_chips(amount)} unchallenged. The others scatter.",
            f"Nobody dares. {name} collects {_chips(amount)}.",
        )
    )


def revenge_line(winner: str, loser: str, rng: random.Random) -> str:
    return rng.choice(
        (
            f"{winner} finally gets one back on {loser}. The feud continues.",
            f"Revenge, served cold: {winner} over {loser}.",
        )
    )


def feud_line(a: str, b: str, times: int, rng: random.Random) -> str:
    return rng.choice(
        (
            f"{a} and {b}, again. Round {times + 1} of a long feud.",
            f"Old rivals {a} and {b} lock horns once more.",
        )
    )

"""Hand equity by Monte Carlo simulation.

Equity is the share of the pot a hand is expected to win if every hand is run
out to showdown. A split pot counts as a fraction: with three hands tied at
the top, each gets one third. For a hand against ``k`` random opponents, we
sample the rest of the board and each opponent's two cards from the unseen
cards, then compare best 5-card hands.

Each simulated deal scores 1 for a win, a fraction for a tie, and 0 for a loss.
The estimate is the mean score. Its standard error is ``sqrt(var / n)``, so
callers can judge how precise an estimate is.

Opponents are assumed to hold random cards. The helper knows nothing about
what the other players have shown or done. That is the honest model for a bot
that has no opponent-range information, and it is what the CFR abstraction
uses too.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations

from backend.engine.cards import FULL_DECK, Card
from backend.engine.evaluator import evaluate

_MAX_BOARD = 5


@dataclass(frozen=True, slots=True)
class EquityEstimate:
    """A Monte Carlo equity estimate with its uncertainty."""

    equity: float  # expected share of the pot, from 0.0 to 1.0
    std_error: float  # standard error of ``equity``
    iterations: int

    def __str__(self) -> str:
        return f"{self.equity:.1%} ± {2 * self.std_error:.1%} (n={self.iterations})"


def _validate(hole: Sequence[Card], board: Sequence[Card], opponents: int) -> list[Card]:
    """Check the inputs and return the unseen cards."""
    if len(hole) != 2:
        raise ValueError(f"hole cards must be 2, got {len(hole)}")
    if len(board) > _MAX_BOARD:
        raise ValueError(f"board can have at most {_MAX_BOARD} cards, got {len(board)}")
    if opponents < 1:
        raise ValueError("need at least one opponent")
    known = [*hole, *board]
    known_set = set(known)
    if len(known_set) != len(known):
        raise ValueError("duplicate cards")
    unseen = [card for card in FULL_DECK if card not in known_set]
    needed = (_MAX_BOARD - len(board)) + 2 * opponents
    if needed > len(unseen):
        raise ValueError(f"{opponents} opponents do not fit in the deck")
    return unseen


def estimate_equity(
    hole: Sequence[Card],
    board: Sequence[Card] = (),
    *,
    opponents: int = 1,
    iterations: int = 2_000,
    seed: int | None = None,
) -> EquityEstimate:
    """Estimate the equity of ``hole`` on ``board`` against ``opponents`` random hands.

    The same ``seed`` always gives the same estimate.
    """
    unseen = _validate(hole, board, opponents)
    if iterations < 1:
        raise ValueError("iterations must be positive")

    rng = random.Random(seed)
    rand = rng.random
    hole_cards = tuple(hole)
    board_cards = tuple(board)
    board_needed = _MAX_BOARD - len(board_cards)
    draw = board_needed + 2 * opponents
    pool = unseen  # always a permutation of the unseen cards

    total = 0.0
    total_sq = 0.0
    for _ in range(iterations):
        # Partial Fisher-Yates: the first ``draw`` slots become a uniform random
        # sample. Shuffling the same permutation again each time stays uniform,
        # so we never copy the deck. This was ~2x faster than random.sample in
        # profiling, which was the top hot spot.
        for i in range(draw):
            j = i + int(rand() * (len(pool) - i))
            pool[i], pool[j] = pool[j], pool[i]
        full_board = board_cards + tuple(pool[:board_needed])
        ours = evaluate(hole_cards + full_board)

        best_other = -1
        tied_others = 0  # opponents sharing the best opposing hand
        for j in range(opponents):
            start = board_needed + 2 * j
            theirs = evaluate(tuple(pool[start : start + 2]) + full_board)
            if theirs > best_other:
                best_other = theirs
                tied_others = 1
            elif theirs == best_other:
                tied_others += 1
        if ours > best_other:
            share = 1.0
        elif ours == best_other:
            share = 1.0 / (tied_others + 1)  # split the pot with everyone tied with us
        else:
            share = 0.0
        total += share
        total_sq += share * share

    mean = total / iterations
    variance = max(total_sq / iterations - mean * mean, 0.0)
    std_error = math.sqrt(variance / iterations)
    return EquityEstimate(mean, std_error, iterations)


def exact_equity_heads_up(hole: Sequence[Card], board: Sequence[Card]) -> float:
    """Exact equity against one random hand, by enumerating every possibility.

    Only defined once the turn is out (four board cards), because a flop would
    need over a million evaluations. Used by the tests as ground truth for the
    Monte Carlo estimator.
    """
    if len(board) < 4:
        raise ValueError("exact enumeration needs the turn or river on the board")
    unseen = _validate(hole, board, opponents=1)
    board_needed = _MAX_BOARD - len(board)

    total = 0.0
    count = 0
    for runout in combinations(unseen, board_needed):
        full_board = (*board, *runout)
        remaining = [card for card in unseen if card not in runout]
        ours = evaluate((*hole, *full_board))
        for opponent in combinations(remaining, 2):
            theirs = evaluate((*opponent, *full_board))
            total += 1.0 if ours > theirs else 0.5 if ours == theirs else 0.0
            count += 1
    return total / count

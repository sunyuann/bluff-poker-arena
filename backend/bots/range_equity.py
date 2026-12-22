"""Equity against *inferred* opponent ranges, for any number of opponents.

:func:`backend.bots.equity.estimate_equity` deals every opponent two random
cards. That is the right model for a bot that knows nothing, but a player who
just raised three streets does not hold random cards. Here each opponent's hand
is drawn from a weight vector over the 1,326 combos (typically the Bayesian
posterior from :class:`backend.engine.ranges.RangeTracker`), so equity falls
when the table shows strength and rises when it shows weakness.

Opponents' hands are sampled one at a time and re-drawn on a card collision.
That is plain rejection sampling: unbiased for a single opponent and a very
close approximation for several.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_left
from collections.abc import Sequence
from itertools import accumulate

from backend.bots.equity import EquityEstimate
from backend.engine.cards import FULL_DECK, Card
from backend.engine.evaluator import evaluate
from backend.engine.ranges import COMBOS

_MAX_BOARD = 5
_REDRAWS = 8


def range_equity(
    hole: Sequence[Card],
    board: Sequence[Card],
    ranges: Sequence[Sequence[float]],
    *,
    iterations: int = 800,
    seed: int | None = None,
) -> EquityEstimate:
    """Share of the pot ``hole`` wins against opponents drawn from ``ranges``."""
    if not ranges:
        raise ValueError("need at least one opponent range")
    if len(hole) != 2:
        raise ValueError(f"hole cards must be 2, got {len(hole)}")
    if iterations < 1:
        raise ValueError("iterations must be positive")

    rng = random.Random(seed)
    dead = {int(c) for c in (*hole, *board)}
    cums: list[list[float]] = []
    for weights in ranges:
        if len(weights) != len(COMBOS):
            raise ValueError("a range must have one weight per combo (1,326)")
        masked = [
            0.0 if (int(a) in dead or int(b) in dead) else w
            for w, (a, b) in zip(weights, COMBOS, strict=True)
        ]
        cum = list(accumulate(masked))
        if cum[-1] <= 0:
            raise ValueError("opponent range has no combos left that fit the board")
        cums.append(cum)

    deck = [c for c in FULL_DECK if int(c) not in dead]
    needed = _MAX_BOARD - len(board)
    hole_cards = tuple(hole)
    board_cards = tuple(board)

    total = total_sq = 0.0
    done = 0
    for _ in range(iterations):
        used: set[int] = set()
        hands: list[tuple[Card, Card]] = []
        for cum in cums:
            for _try in range(_REDRAWS):
                a, b = COMBOS[bisect_left(cum, rng.random() * cum[-1])]
                if int(a) not in used and int(b) not in used:
                    used.add(int(a))
                    used.add(int(b))
                    hands.append((a, b))
                    break
            else:
                break
        if len(hands) != len(cums):
            continue

        pool = [c for c in deck if int(c) not in used]
        full_board = board_cards + tuple(rng.sample(pool, needed)) if needed else board_cards
        ours = evaluate(hole_cards + full_board)
        best_other = -1
        tied = 0
        for hand in hands:
            theirs = evaluate(hand + full_board)
            if theirs > best_other:
                best_other, tied = theirs, 1
            elif theirs == best_other:
                tied += 1
        share = 1.0 if ours > best_other else 1.0 / (tied + 1) if ours == best_other else 0.0
        total += share
        total_sq += share * share
        done += 1

    if done == 0:
        raise ValueError("could not sample any consistent opponent hands")
    mean = total / done
    variance = max(total_sq / done - mean * mean, 0.0)
    return EquityEstimate(mean, math.sqrt(variance / done), done)

"""Known-hand runout equities — the TV overlay.

Unlike :func:`backend.bots.equity.estimate_equity` (equity vs *random*
opponents), this scores each live hole against the other *known* holes on the
same board. Flop/turn/river enumerate remaining cards; preflop Monte Carlos.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from itertools import combinations

from backend.engine.cards import FULL_DECK, Card
from backend.engine.evaluator import evaluate

_MAX_BOARD = 5


def known_hand_equities(
    holes: Sequence[Sequence[Card]],
    board: Sequence[Card] = (),
    *,
    iterations: int = 240,
    seed: int | None = None,
) -> tuple[tuple[float, ...], int, bool]:
    """Return ``(equities, samples, exact)`` for known holes sharing ``board``.

    Equities sum to 1. ``exact`` is True when every remaining runout was
    enumerated (flop, turn, river, or a complete board).
    """
    n = len(holes)
    if n < 2:
        raise ValueError("need at least two hands")
    hole_t = [tuple(h) for h in holes]
    if any(len(h) != 2 for h in hole_t):
        raise ValueError("each hole must be two cards")
    board_t = tuple(board)
    if len(board_t) > _MAX_BOARD:
        raise ValueError("board can have at most 5 cards")
    used = [c for h in hole_t for c in h]
    used.extend(board_t)
    if len(set(used)) != len(used):
        raise ValueError("duplicate cards")
    unseen = [c for c in FULL_DECK if c not in set(used)]
    need = _MAX_BOARD - len(board_t)
    totals = [0.0] * n

    def score(full_board: tuple[Card, ...]) -> None:
        values = [evaluate((*hole_t[i], *full_board)) for i in range(n)]
        best = max(values)
        winners = [i for i, v in enumerate(values) if v == best]
        share = 1.0 / len(winners)
        for i in winners:
            totals[i] += share

    if need == 0:
        score(board_t)
        return tuple(totals), 1, True

    if need <= 2:
        count = 0
        for runout in combinations(unseen, need):
            score((*board_t, *runout))
            count += 1
        return tuple(t / count for t in totals), count, True

    if iterations < 1:
        raise ValueError("iterations must be positive")
    rng = random.Random(seed)
    pool = list(unseen)
    for _ in range(iterations):
        for i in range(need):
            j = i + int(rng.random() * (len(pool) - i))
            pool[i], pool[j] = pool[j], pool[i]
        score(board_t + tuple(pool[:need]))
    return tuple(t / iterations for t in totals), iterations, False

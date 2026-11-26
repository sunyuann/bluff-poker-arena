"""Main pot / side pot construction.

When players are all-in for different amounts, a player can only win from
each opponent what they themselves put in. We therefore slice the chips into
layers at every distinct contribution level:

    A all-in 100, B all-in 250, C calls 400 (D folded after putting in 50)

    level 100: 100 from A, B, C + 50 from D  -> main pot 350, eligible A B C
    level 250: 150 from B and C              -> side pot 300, eligible B C
    level 400: 150 from C only               -> 150, eligible C

The engine returns uncalled bets before calling this function, so normally the
top layer always has at least two contributors. Folded players' chips go into
the pots, but those players are never eligible to win them.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Pot:
    amount: int
    eligible: tuple[int, ...]  # seats that can win this pot


def compute_pots(contributions: Mapping[int, int], live_seats: Collection[int]) -> list[Pot]:
    """Split total hand contributions (seat -> chips) into pots.

    Adjacent layers with the same eligible players are merged into one pot.
    """
    pots: list[Pot] = []
    orphaned = 0  # chips from a layer no live player reached (defensive; see below)
    previous_level = 0
    for level in sorted({c for c in contributions.values() if c > 0}):
        layer = sum(min(c, level) - min(c, previous_level) for c in contributions.values())
        previous_level = level
        eligible = tuple(
            sorted(seat for seat, c in contributions.items() if c >= level and seat in live_seats)
        )
        if not eligible:
            # Only folded players put chips in this deep. That cannot happen
            # after uncalled bets are returned, but if it did, the chips belong
            # with the pot below, never lost.
            if pots:
                last = pots[-1]
                pots[-1] = Pot(last.amount + layer, last.eligible)
            else:
                orphaned += layer
            continue
        if pots and pots[-1].eligible == eligible:
            last = pots[-1]
            pots[-1] = Pot(last.amount + layer + orphaned, eligible)
        else:
            pots.append(Pot(layer + orphaned, eligible))
        orphaned = 0
    return pots

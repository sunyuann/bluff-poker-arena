"""Card and bet abstractions for heads-up Hold'em MCCFR.

Card abstraction
    Hands are bucketed by equity against a random opposing hand. Preflop uses a
    precomputed table over the 169 canonical starting hands (about 10 buckets).
    Postflop buckets are computed on the fly from the Monte Carlo equity helper.

Bet abstraction
    Actions collapse to: fold, check/call, half-pot, pot, all-in. At play time,
    a real opponent bet is mapped to the nearest abstract size so the trained
    strategy can be queried.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from backend.bots.equity import estimate_equity
from backend.engine.cards import Card, Rank

# Abstract action labels (strings keep StrategyStore serialisation simple).
FOLD = "fold"
CHECK_CALL = "check_call"
HALF_POT = "half_pot"
POT = "pot"
ALL_IN = "all_in"

PREFLOP_BUCKETS = 10
POSTFLOP_BUCKETS = 5

_PREFLOP_TABLE: dict[str, int] | None = None
_TABLE_PATH = Path(__file__).with_name("preflop_buckets.json")


def canonical_hand(hole: Sequence[Card]) -> str:
    """Return the 169-hand class label, e.g. ``AKs``, ``AKo``, ``77``."""
    high, low = sorted((hole[0], hole[1]), key=lambda c: int(c.rank), reverse=True)
    suited = "s" if hole[0].suit == hole[1].suit else "o"
    if high.rank == low.rank:
        return f"{high.rank.char}{low.rank.char}"
    return f"{high.rank.char}{low.rank.char}{suited}"


def _all_canonical_holes() -> list[tuple[Card, Card, str]]:
    """One representative hole-card pair per canonical class."""
    from backend.engine.cards import Suit

    out: list[tuple[Card, Card, str]] = []
    ranks = list(Rank)
    for i, high in enumerate(ranks):
        for low in ranks[: i + 1]:
            if high == low:
                hole = (Card.of(high, Suit.SPADES), Card.of(low, Suit.HEARTS))
                out.append((hole[0], hole[1], canonical_hand(hole)))
            else:
                suited = (Card.of(high, Suit.SPADES), Card.of(low, Suit.SPADES))
                off = (Card.of(high, Suit.SPADES), Card.of(low, Suit.HEARTS))
                out.append((suited[0], suited[1], canonical_hand(suited)))
                out.append((off[0], off[1], canonical_hand(off)))
    return out


def build_preflop_bucket_table(
    *,
    buckets: int = PREFLOP_BUCKETS,
    iterations: int = 3_000,
    seed: int = 0,
) -> dict[str, int]:
    """Map each canonical hand to a bucket index by preflop equity vs one random hand."""
    equities: list[tuple[str, float]] = []
    for c0, c1, label in _all_canonical_holes():
        est = estimate_equity((c0, c1), opponents=1, iterations=iterations, seed=seed)
        equities.append((label, est.equity))
    equities.sort(key=lambda le: le[1])  # weakest -> strongest
    table: dict[str, int] = {}
    n = len(equities)
    for i, (label, _) in enumerate(equities):
        # Even quantiles over the 169 hands.
        table[label] = min(buckets - 1, i * buckets // n)
    return table


def save_preflop_table(table: dict[str, int], path: Path | str = _TABLE_PATH) -> None:
    Path(path).write_text(json.dumps(table, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_preflop_table(path: Path | str = _TABLE_PATH) -> dict[str, int]:
    return {k: int(v) for k, v in json.loads(Path(path).read_text(encoding="utf-8")).items()}


def preflop_bucket(hole: Sequence[Card], table: dict[str, int] | None = None) -> int:
    global _PREFLOP_TABLE
    if table is None:
        if _PREFLOP_TABLE is None:
            if _TABLE_PATH.exists():
                _PREFLOP_TABLE = load_preflop_table()
            else:
                _PREFLOP_TABLE = build_preflop_bucket_table()
                save_preflop_table(_PREFLOP_TABLE)
        table = _PREFLOP_TABLE
    return table[canonical_hand(hole)]


def postflop_bucket(
    hole: Sequence[Card],
    board: Sequence[Card],
    *,
    buckets: int = POSTFLOP_BUCKETS,
    iterations: int = 150,
    seed: int | None = None,
) -> int:
    """Bucket a made/drawing hand by current equity vs one random opponent."""
    equity = estimate_equity(hole, board, opponents=1, iterations=iterations, seed=seed).equity
    # equity in [0, 1] -> bucket 0 .. buckets-1
    return min(buckets - 1, int(equity * buckets))


def hand_bucket(hole: Sequence[Card], board: Sequence[Card] = ()) -> int:
    return preflop_bucket(hole) if not board else postflop_bucket(hole, board)


def raise_size(pot: int, fraction: float, to_call: int, stack: int) -> int:
    """Chips to add for a raise/bet of ``fraction`` pots, capped by the stack."""
    # "Raise to" style: current commitment on street is handled by the caller.
    # Here we return the *additional* chips beyond the call.
    target_add = max(1, int(pot * fraction))
    return min(stack, to_call + target_add)


def abstract_actions(
    *,
    to_call: int,
    stack: int,
    pot: int,
    can_raise: bool,
) -> tuple[str, ...]:
    """Legal abstract actions for the current decision."""
    actions: list[str] = []
    if to_call == 0:
        actions.append(CHECK_CALL)  # check
    else:
        actions.append(FOLD)
        if stack > 0:
            actions.append(CHECK_CALL)  # call (or all-in call if short)
    if can_raise and stack > to_call:
        remaining = stack - to_call
        half = raise_size(pot, 0.5, to_call, stack) - to_call
        pot_bet = raise_size(pot, 1.0, to_call, stack) - to_call
        # Only offer sizes that are meaningfully distinct and affordable.
        if half > 0 and half < remaining:
            actions.append(HALF_POT)
        if pot_bet > half and pot_bet < remaining:
            actions.append(POT)
        actions.append(ALL_IN)
    # Deduplicate while preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for action in actions:
        if action not in seen:
            seen.add(action)
            out.append(action)
    return tuple(out)


def abstract_to_raise_to(
    action: str,
    *,
    street_bet: int,
    to_call: int,
    stack: int,
    pot: int,
) -> int:
    """Convert an abstract aggressive action into a raise-to amount."""
    max_to = street_bet + stack
    if action == HALF_POT:
        add = raise_size(pot, 0.5, to_call, stack)
        return min(max_to, street_bet + add)
    if action == POT:
        add = raise_size(pot, 1.0, to_call, stack)
        return min(max_to, street_bet + add)
    if action == ALL_IN:
        return max_to
    raise ValueError(f"{action} is not an aggressive abstract action")


def map_real_bet_to_abstract(
    raise_to: int,
    *,
    street_bet: int,
    to_call: int,
    stack: int,
    pot: int,
) -> str:
    """Map a real raise-to amount onto the nearest abstract aggressive size."""
    candidates = []
    for action in (HALF_POT, POT, ALL_IN):
        try:
            target = abstract_to_raise_to(
                action, street_bet=street_bet, to_call=to_call, stack=stack, pot=pot
            )
        except ValueError:
            continue
        candidates.append((abs(target - raise_to), action))
    if not candidates:
        return ALL_IN
    candidates.sort()
    return candidates[0][1]

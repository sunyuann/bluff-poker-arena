"""Bayesian range inference from public information.

Nobody at the table knows another player's cards, but every action is evidence.
:class:`RangeTracker` keeps, for each live seat, a probability weight over all
1,326 two-card combinations and applies Bayes' rule after each action::

    posterior(combo) ∝ prior(combo) x P(action | combo strength, situation)

The likelihood comes from a small, transparent *population model*
(:func:`action_likelihood`): strong hands raise, medium hands call, weak hands
fold, and a thin slice of the weakest hands bluff. Thresholds move with pot
odds and bet size, so a pot-sized raise implies a stronger range than a min-bet.

It uses **only public events** (board, bets, folds), so the result is safe to
show to every seat. Hand strength is a percentile in ``[0, 1]``:

* preflop — equity vs a random hand, from ``preflop_strength.json``;
* postflop — made-hand rank among all unblocked combos, blended with a
  one-card lookahead (so draws are not treated as air on the flop and turn).

The 169-class grid (``13 x 13``, pairs on the diagonal, suited above, offsuit
below) is what the UI paints.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from backend.engine.actions import ActionType
from backend.engine.cards import FULL_DECK, RANK_CHARS, Card
from backend.engine.evaluator import evaluate
from backend.engine.events import (
    BlindPosted,
    Event,
    HandEnded,
    HandStarted,
    PlayerActed,
    RangeUpdate,
    StreetDealt,
)
from backend.engine.observation import Street

GRID = 13
NUM_CLASSES = GRID * GRID
NUM_COMBOS = 1326

_GRID_RANKS = RANK_CHARS[::-1]  # "AKQJT98765432"
_STRENGTH_PATH = Path(__file__).with_name("preflop_strength.json")


def grid_label(index: int) -> str:
    """``"AKs"`` / ``"AKo"`` / ``"77"`` for a flat 13x13 grid index."""
    row, col = divmod(index, GRID)
    if row == col:
        return _GRID_RANKS[row] * 2
    if row < col:
        return f"{_GRID_RANKS[row]}{_GRID_RANKS[col]}s"
    return f"{_GRID_RANKS[col]}{_GRID_RANKS[row]}o"


GRID_LABELS: tuple[str, ...] = tuple(grid_label(i) for i in range(NUM_CLASSES))
_LABEL_TO_INDEX = {label: i for i, label in enumerate(GRID_LABELS)}


def class_index(c1: int, c2: int) -> int:
    """Flat grid index for two hole cards."""
    r1, r2 = 12 - c1 // 4, 12 - c2 // 4
    hi, lo = (r1, r2) if r1 <= r2 else (r2, r1)
    if hi == lo:
        return hi * GRID + lo
    return hi * GRID + lo if c1 % 4 == c2 % 4 else lo * GRID + hi


COMBOS: tuple[tuple[Card, Card], ...] = tuple(
    (FULL_DECK[i], FULL_DECK[j]) for i in range(52) for j in range(i + 1, 52)
)
COMBO_CLASS: tuple[int, ...] = tuple(class_index(a, b) for a, b in COMBOS)
_CLASS_COMBOS = [0] * NUM_CLASSES
for _cls in COMBO_CLASS:
    _CLASS_COMBOS[_cls] += 1


def combo_index(c1: int, c2: int) -> int:
    """Index of a hole-card pair in :data:`COMBOS` (order-insensitive)."""
    a, b = (c1, c2) if c1 < c2 else (c2, c1)
    return a * 51 - a * (a - 1) // 2 + (b - a - 1)


# ----------------------------------------------------------------- strength


def _chen_like(label: str) -> float:
    """Fallback preflop score if the equity table is missing."""
    hi = _GRID_RANKS.index(label[0])
    lo = _GRID_RANKS.index(label[1])
    score = (26 - hi - lo) / 2.0
    if label[0] == label[1]:
        score += 6
    if label.endswith("s"):
        score += 2
    score -= max(0, abs(hi - lo) - 1) * 0.8
    return score


@lru_cache(maxsize=1)
def _preflop_percentiles() -> tuple[float, ...]:
    """Combo-weighted percentile of each grid class (0 = worst, 1 = best)."""
    scores: dict[int, float] = {}
    if _STRENGTH_PATH.exists():
        raw = json.loads(_STRENGTH_PATH.read_text(encoding="utf-8"))
        for label, equity in raw.items():
            scores[_LABEL_TO_INDEX[label]] = float(equity)
    else:
        for i, label in enumerate(GRID_LABELS):
            scores[i] = _chen_like(label)
    ordered = sorted(scores, key=lambda i: scores[i])
    out = [0.0] * NUM_CLASSES
    below = 0.0
    j = 0
    while j < len(ordered):
        k = j
        group_combos = 0.0
        while k < len(ordered) and scores[ordered[k]] == scores[ordered[j]]:
            group_combos += _CLASS_COMBOS[ordered[k]]
            k += 1
        pct = (below + group_combos / 2) / NUM_COMBOS
        for idx in ordered[j:k]:
            out[idx] = pct
        below += group_combos
        j = k
    return tuple(out)


def _percentiles(values: list[int]) -> list[float]:
    """Percentile (ties split) of each value within the list."""
    n = len(values)
    order = sorted(range(n), key=values.__getitem__)
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j < n and values[order[j]] == values[order[i]]:
            j += 1
        pct = (i + j) / 2 / n
        for pos in range(i, j):
            out[order[pos]] = pct
        i = j
    return out


@lru_cache(maxsize=512)
def board_strengths(board: tuple[int, ...]) -> tuple[float, ...]:
    """Per-combo strength percentile on ``board`` (``-1`` where blocked).

    Preflop uses the starting-hand table. Flop and turn blend the current
    made-hand percentile with the average percentile after one more card.
    """
    if not board:
        table = _preflop_percentiles()
        return tuple(table[c] for c in COMBO_CLASS)

    dead = set(board)
    live = [i for i, (a, b) in enumerate(COMBOS) if a not in dead and b not in dead]
    now_vals = [evaluate((*COMBOS[i], *board)) for i in live]
    now = _percentiles(now_vals)

    strength = [-1.0] * NUM_COMBOS
    if len(board) >= 5:
        for pos, i in enumerate(live):
            strength[i] = now[pos]
        return tuple(strength)

    # One-card lookahead: average percentile over every possible next card.
    ahead = [0.0] * len(live)
    cards = 0
    for nxt in FULL_DECK:
        if nxt in dead:
            continue
        sub = [pos for pos, i in enumerate(live) if nxt not in COMBOS[i]]
        vals = [evaluate((*COMBOS[live[pos]], *board, nxt)) for pos in sub]
        pcts = _percentiles(vals)
        for pos, pct in zip(sub, pcts, strict=True):
            ahead[pos] += pct
        # A blocked combo just skips this card; normalise per combo below.
        cards += 1
    # Each combo is blocked by exactly 2 of the unseen cards.
    denom = max(cards - 2, 1)
    for pos, i in enumerate(live):
        strength[i] = 0.5 * now[pos] + 0.5 * (ahead[pos] / denom)
    return tuple(strength)


# --------------------------------------------------------------- likelihood


def _sig(x: float) -> float:
    if x < -30:
        return 0.0
    if x > 30:
        return 1.0
    return 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True, slots=True)
class ActionStyle:
    """How one player's actions differ from the population model.

    Learned opponent tendencies plug in here: someone who bets constantly has
    more bluffs and weaker bets (``bluff_scale`` > 1, ``bet_shift`` < 0); someone
    who folds a lot needs a stronger hand to continue (``call_shift`` > 0).
    """

    bluff_scale: float = 1.0
    bet_shift: float = 0.0  # added to the strength needed to bet or raise
    call_shift: float = 0.0  # added to the strength needed to call


def action_likelihood(
    strength: float,
    kind: str,
    *,
    to_call: int,
    pot_before: int,
    size: float,
    style: ActionStyle | None = None,
) -> float:
    """P(action | hand strength) under the population model.

    ``kind`` is ``fold`` | ``passive`` (check/call) | ``aggr`` (bet/raise).
    ``size`` is the wager as a fraction of the pot it was made into.
    """
    tau = 0.09
    bluff_scale = style.bluff_scale if style else 1.0
    bet_shift = style.bet_shift if style else 0.0
    call_shift = style.call_shift if style else 0.0
    bluff = min(0.5, 0.10 * bluff_scale) * _sig((0.25 - strength) / 0.07)
    # Non-aggressive actions integrate over bet sizes; use a typical 2/3 pot.
    size = size if kind == "aggr" else 0.66
    if to_call <= 0:
        t_bet = 0.50 + 0.10 * min(size, 1.5) + bet_shift
        p_aggr = min(0.97, 0.9 * _sig((strength - t_bet) / tau) + bluff)
        return p_aggr if kind == "aggr" else 1.0 - p_aggr

    pot_odds = to_call / max(pot_before + to_call, 1)
    t_call = min(0.85, 0.10 + 1.10 * pot_odds + call_shift)
    t_raise = max(t_call + 0.22, 0.70 + bet_shift) + 0.06 * min(size, 1.5)
    p_aggr = min(0.97, 0.9 * _sig((strength - t_raise) / tau) + bluff)
    p_fold = (1.0 - p_aggr) * _sig((t_call - strength) / tau)
    if kind == "aggr":
        return p_aggr
    if kind == "fold":
        return p_fold
    return max(0.0, 1.0 - p_aggr - p_fold)


def classify(action: ActionType) -> str:
    if action is ActionType.FOLD:
        return "fold"
    if action in (ActionType.BET, ActionType.RAISE):
        return "aggr"
    return "passive"


# ------------------------------------------------------------------ tracker

_FLOOR = 0.01  # never let a single action fully rule out a hand


class RangeTracker:
    """Fold public events into per-seat posterior ranges."""

    def __init__(self, style_of: Callable[[int, Street], ActionStyle | None] | None = None) -> None:
        # Optional: per-seat style (from learned opponent tendencies), asked for
        # *before* each action is folded in so the action never explains itself.
        self._style_of = style_of
        self.board: tuple[Card, ...] = ()
        self.street = Street.PREFLOP
        self.weights: dict[int, list[float]] = {}
        self.live: set[int] = set()
        self._totals: dict[int, int] = {}
        self.enabled = True

    # ---- queries

    def range_of(self, seat: int) -> list[float] | None:
        w = self.weights.get(seat)
        return None if w is None else list(w)

    def mass(self, seat: int) -> tuple[float, ...]:
        """Probability mass per grid class (sums to 1)."""
        w = self.weights.get(seat)
        if w is None:
            return tuple(0.0 for _ in range(NUM_CLASSES))
        mass = [0.0] * NUM_CLASSES
        for i, wi in enumerate(w):
            if wi:
                mass[COMBO_CLASS[i]] += wi
        return tuple(mass)

    # ---- event feed

    def observe(self, event: Event) -> list[RangeUpdate]:
        if isinstance(event, HandStarted):
            self._start(event)
            return []
        if isinstance(event, BlindPosted):
            self._totals[event.seat] = self._totals.get(event.seat, 0) + event.amount
            return []
        if isinstance(event, StreetDealt):
            return self._street(event)
        if isinstance(event, PlayerActed):
            return self._acted(event)
        if isinstance(event, HandEnded):
            self.weights.clear()
            self.live.clear()
        return []

    def _start(self, event: HandStarted) -> None:
        self.board = ()
        self.street = Street.PREFLOP
        uniform = 1.0 / NUM_COMBOS
        self.weights = {s: [uniform] * NUM_COMBOS for s in event.dealt_in}
        self.live = set(event.dealt_in)
        self._totals = dict.fromkeys(event.dealt_in, 0)

    def _street(self, event: StreetDealt) -> list[RangeUpdate]:
        self.board = tuple(event.board)
        self.street = event.street
        self._totals = dict.fromkeys(self.weights, 0)
        dead = set(self.board)
        blocked = [i for i, (a, b) in enumerate(COMBOS) if a in dead or b in dead]
        out: list[RangeUpdate] = []
        for seat in sorted(self.live):
            w = self.weights[seat]
            for i in blocked:
                w[i] = 0.0
            self._normalise(w)
            out.append(self._update(seat, "board"))
        return out

    def _acted(self, event: PlayerActed) -> list[RangeUpdate]:
        seat = event.seat
        if seat not in self.weights:
            return []
        before = self._totals.get(seat, 0)
        top = max(self._totals.values(), default=0)
        to_call = max(0, top - before)
        self._totals[seat] = event.street_total
        if event.action is ActionType.FOLD:
            self.live.discard(seat)
            return []
        pot_before = max(event.pot - event.added, 1)
        kind = classify(event.action)
        size = event.added / max(pot_before + to_call, 1) if kind == "aggr" else 0.0
        strengths = board_strengths(tuple(int(c) for c in self.board))
        style = self._style_of(seat, self.street) if self._style_of else None
        w = self.weights[seat]
        for i, s in enumerate(strengths):
            if w[i] == 0.0 or s < 0:
                w[i] = 0.0
                continue
            like = action_likelihood(
                s, kind, to_call=to_call, pot_before=pot_before, size=size, style=style
            )
            w[i] *= max(like, _FLOOR)
        self._normalise(w)
        return [self._update(seat, event.action.value)]

    @staticmethod
    def _normalise(w: list[float]) -> None:
        total = sum(w)
        if total <= 0:
            # Evidence contradicted every combo (should not happen with the
            # floor); fall back to uniform over unblocked combos.
            n = len(w)
            for i in range(n):
                w[i] = 1.0 / n
            return
        inv = 1.0 / total
        for i in range(len(w)):
            w[i] *= inv

    def _update(self, seat: int, cause: str) -> RangeUpdate:
        w = self.weights[seat]
        strengths = board_strengths(tuple(int(c) for c in self.board))
        sq = sum(x * x for x in w)
        mean = sum(x * s for x, s in zip(w, strengths, strict=True) if s >= 0 and x > 0)
        mass = self.mass(seat)
        return RangeUpdate(
            seat=seat,
            street=self.street,
            mass=tuple(round(m, 5) for m in mass),
            combos=round(1.0 / sq, 1) if sq > 0 else 0.0,
            strength=round(mean, 4),
            cause=cause,
        )


def weights_for_cards(cards: Sequence[Card]) -> int:
    """Index of a two-card holding in :data:`COMBOS`."""
    return combo_index(int(cards[0]), int(cards[1]))

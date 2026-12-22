"""Learn how each opponent plays, hand by hand, from public actions alone.

The model counts two things per opponent, separately before and after the flop:

* **fold to aggression** — how often they fold when facing a bet or raise;
* **aggression** — how often they bet or raise when they could (nobody has bet
  yet this street).

Those two numbers are what exploitation needs: a player who folds too much
should be bluffed, one who never folds should only be bet for value, and one
who bets constantly is bluffing a lot, so their bets deserve more calls.

Early on the counts are tiny and noisy, so each rate starts at a "typical
player" value and moves toward what has been seen as evidence piles up
(a Beta prior worth :data:`PRIOR_WEIGHT` hands). The :attr:`Profile.confidence`
tells callers how far to trust it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.engine.actions import ActionType
from backend.engine.events import Event, HandStarted, PlayerActed, StreetDealt
from backend.engine.observation import Street

# What a typical player does; also what an unknown opponent is assumed to do.
BASE_FOLD = {"pre": 0.45, "post": 0.40}
BASE_AGGR = {"pre": 0.40, "post": 0.35}
PRIOR_WEIGHT = 10.0  # pseudo-observations behind the baseline
FULL_CONFIDENCE = 30  # spots seen for the evidence to be fully trusted


@dataclass(slots=True)
class _Counts:
    faced: int = 0  # spots facing a bet/raise
    folded: int = 0
    opened: int = 0  # spots with nothing to call and a chance to bet
    bet: int = 0


@dataclass(frozen=True, slots=True)
class Profile:
    """An opponent's smoothed tendencies. ``pre`` / ``post`` = before / after the flop."""

    fold_pre: float
    fold_post: float
    aggr_pre: float
    aggr_post: float
    faced: int  # total spots facing aggression, all streets
    opened: int  # total spots with a chance to bet, all streets

    def fold_to_aggression(self, street: Street) -> float:
        return self.fold_pre if street is Street.PREFLOP else self.fold_post

    def aggression(self, street: Street) -> float:
        return self.aggr_pre if street is Street.PREFLOP else self.aggr_post

    @property
    def confidence(self) -> float:
        """0 (nothing seen) to 1 (enough hands to act on)."""
        return min(1.0, min(self.faced, self.opened) / FULL_CONFIDENCE)


NEUTRAL = Profile(BASE_FOLD["pre"], BASE_FOLD["post"], BASE_AGGR["pre"], BASE_AGGR["post"], 0, 0)


@dataclass(slots=True)
class OpponentModel:
    """Feed it every public event; ask it for a :class:`Profile` per seat."""

    _pre: dict[int, _Counts] = field(default_factory=dict)
    _post: dict[int, _Counts] = field(default_factory=dict)
    _street: Street = Street.PREFLOP
    _aggressor: int | None = None  # who made the last bet/raise this street

    def observe(self, event: Event) -> None:
        if isinstance(event, HandStarted):
            self._street = Street.PREFLOP
            self._aggressor = None
        elif isinstance(event, StreetDealt):
            self._street = event.street
            self._aggressor = None
        elif isinstance(event, PlayerActed):
            self._record(event)

    def _record(self, event: PlayerActed) -> None:
        table = self._pre if self._street is Street.PREFLOP else self._post
        counts = table.setdefault(event.seat, _Counts())
        aggressive = event.action in (ActionType.BET, ActionType.RAISE)
        if self._aggressor is not None and self._aggressor != event.seat:
            counts.faced += 1
            if event.action is ActionType.FOLD:
                counts.folded += 1
        elif self._aggressor is None:
            counts.opened += 1
            if aggressive:
                counts.bet += 1
        if aggressive:
            self._aggressor = event.seat

    def profile(self, seat: int) -> Profile:
        pre = self._pre.get(seat, _Counts())
        post = self._post.get(seat, _Counts())
        return Profile(
            fold_pre=_shrink(pre.folded, pre.faced, BASE_FOLD["pre"]),
            fold_post=_shrink(post.folded, post.faced, BASE_FOLD["post"]),
            aggr_pre=_shrink(pre.bet, pre.opened, BASE_AGGR["pre"]),
            aggr_post=_shrink(post.bet, post.opened, BASE_AGGR["post"]),
            faced=pre.faced + post.faced,
            opened=pre.opened + post.opened,
        )


def _shrink(hits: int, trials: int, baseline: float) -> float:
    """Observed rate, pulled toward ``baseline`` while there is little data."""
    return (hits + PRIOR_WEIGHT * baseline) / (trials + PRIOR_WEIGHT)

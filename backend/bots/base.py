"""The interface every bot implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from backend.engine.actions import ActionType
from backend.engine.events import Event
from backend.engine.observation import PlayerObservation


@dataclass(frozen=True, slots=True)
class Insight:
    """Structured decision telemetry for the Decision Lab HUD.

    Equity bots fill ``equity`` / thresholds; CFR fills ``mix``. Spectators
    (Live) render gauges from this instead of parsing free-text reasoning.
    """

    equity: float | None = None
    pot_odds: float | None = None
    call_threshold: float | None = None
    raise_threshold: float | None = None
    tag: str = ""  # value | bluff | call | fold | check | cfr | fallback
    mix: tuple[tuple[str, float], ...] = ()  # (action_label, probability)
    # CFR: peak mix weight for the chosen line; training depth for the HUD.
    confidence: float | None = None
    training_iterations: int | None = None
    # CFR strategy map across hand buckets at this spot (fold, passive, aggr).
    heat: tuple[tuple[float, ...], ...] = ()
    heat_bucket: int | None = None
    heat_kind: str = ""
    visits: float | None = None
    # Live subgame solve telemetry (river re-solve).
    solve_iters: int | None = None
    solve_ms: float | None = None
    exploit_pct: float | None = None
    # Fox's read on the opponent(s): who, how often they fold to a bet and
    # bet themselves, how much evidence backs it, and the blueprint's mix
    # *before* that read bent it.
    read_who: str = ""
    read_fold: float | None = None
    read_aggr: float | None = None
    read_confidence: float | None = None
    base_mix: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True, slots=True)
class Decision:
    """A bot's choice plus its explanation.

    ``amount`` is the raise-to total for BET/RAISE and is ignored otherwise.
    ``reasoning`` is shown to spectators only (it may mention the bot's own
    cards). ``table_talk`` is public chat. ``insight`` feeds the Live HUD.
    """

    action: ActionType
    amount: int = 0
    reasoning: str = ""
    table_talk: str | None = None
    insight: Insight | None = None


class Bot(ABC):
    """Base class for all bots.

    Bots are given a :class:`PlayerObservation` containing only information
    their seat is allowed to know. Any decision is accepted; illegal ones are
    corrected to the nearest legal action by whatever runs the game.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.seat: int | None = None

    def bind_seat(self, seat: int) -> None:
        """Tell the bot which seat it occupies. The match runner calls this once."""
        self.seat = seat

    @abstractmethod
    def decide(self, observation: PlayerObservation) -> Decision:
        """Choose an action for the current decision point."""

    def observe(self, event: Event) -> None:  # noqa: B027 - intentionally optional hook
        """Called with every event this bot's seat may see. Override to track
        history (e.g. for tilt or grudges). The default does nothing."""

    def drain_events(self) -> list[Event]:
        """Optional side-channel events (tilt, etc.) produced while observing.

        The match runner publishes these after :meth:`observe`. Default: none.
        """
        return []

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

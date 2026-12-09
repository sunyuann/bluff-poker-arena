"""The interface every bot implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from backend.engine.actions import ActionType
from backend.engine.events import Event
from backend.engine.observation import PlayerObservation


@dataclass(frozen=True, slots=True)
class Decision:
    """A bot's choice plus its explanation.

    ``amount`` is the raise-to total for BET/RAISE and is ignored otherwise.
    ``reasoning`` is shown to spectators only (it may mention the bot's own
    cards). ``table_talk`` is public chat.
    """

    action: ActionType
    amount: int = 0
    reasoning: str = ""
    table_talk: str | None = None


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

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

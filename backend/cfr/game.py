"""Abstract extensive-form game interface for CFR.

Any imperfect-information game that can answer these questions can be trained
with the generic CFR / MCCFR trainers. Chance nodes (dealing cards) are
separate from player nodes.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Protocol, TypeVar

State = TypeVar("State")
Action = TypeVar("Action", bound=Hashable)
InfoSet = TypeVar("InfoSet", bound=Hashable)

CHANCE = -1  # current_player() returns this at chance nodes


class Game(Protocol[State, Action, InfoSet]):  # type: ignore[misc]
    """Minimal game API that CFR needs."""

    @property
    def num_players(self) -> int: ...

    def is_terminal(self, state: State) -> bool: ...

    def utility(self, state: State, player: int) -> float:
        """Payoff for ``player`` at a terminal state (chips won, or +1/-1)."""

    def current_player(self, state: State) -> int:
        """Acting player, or ``CHANCE`` at a chance node."""

    def legal_actions(self, state: State) -> tuple[Action, ...]: ...

    def next_state(self, state: State, action: Action) -> State: ...

    def information_set(self, state: State, player: int) -> InfoSet:
        """What ``player`` can distinguish: never the opponent's private cards."""

    def chance_outcomes(self, state: State) -> tuple[tuple[Action, float], ...]:
        """``(action, probability)`` pairs at a chance node. Empty otherwise."""

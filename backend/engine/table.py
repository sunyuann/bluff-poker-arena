"""A table that runs a sequence of hands.

The table keeps stacks between hands, moves the button, and derives a
deterministic seed for each hand from one table seed. The same table seed
and the same actions reproduce an entire session.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

from backend.engine.events import Event
from backend.engine.state import GameState


class Table:
    def __init__(
        self,
        names: Sequence[str],
        stacks: Sequence[int],
        *,
        small_blind: int,
        big_blind: int,
        seed: int = 0,
        button: int = 0,
    ) -> None:
        if len(names) != len(stacks):
            raise ValueError("names and stacks must have the same length")
        if len(names) < 2:
            raise ValueError("a table needs at least two seats")
        self.names = tuple(names)
        self.stacks = list(stacks)
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.seed = seed
        self.hand_number = 0
        self.button: int | None = None  # set when the first hand starts
        self._initial_button = button
        self._rng = random.Random(seed)
        self._current: GameState | None = None

    @property
    def seats_with_chips(self) -> list[int]:
        return [seat for seat, stack in enumerate(self.stacks) if stack > 0]

    @property
    def can_start_hand(self) -> bool:
        return len(self.seats_with_chips) >= 2

    def set_stack(self, seat: int, amount: int) -> None:
        """Set a seat's stack between hands (rebuys, cash-game resets)."""
        if self._current is not None:
            raise RuntimeError("cannot change stacks during a hand")
        if amount < 0:
            raise ValueError("stack cannot be negative")
        self.stacks[seat] = amount

    def start_hand(self) -> tuple[GameState, list[Event]]:
        if self._current is not None:
            raise RuntimeError("the previous hand has not been ended")
        if not self.can_start_hand:
            raise RuntimeError("need at least two players with chips")

        self.button = self._next_button()
        self.hand_number += 1
        hand_seed = self._rng.getrandbits(64)
        state, events = GameState.start(
            names=self.names,
            stacks=self.stacks,
            button=self.button,
            small_blind=self.small_blind,
            big_blind=self.big_blind,
            seed=hand_seed,
            hand_number=self.hand_number,
        )
        self._current = state
        return state, events

    def end_hand(self, state: GameState) -> None:
        """Record the final stacks of a completed hand."""
        if state is not self._current:
            raise RuntimeError("that hand is not this table's current hand")
        if not state.is_complete:
            raise RuntimeError("the hand is not complete")
        self.stacks = [p.stack for p in state.players]
        self._current = None

    def _next_button(self) -> int:
        """Moving button: it advances to the next seat that has chips.

        Busted seats are skipped. A full "dead button" rule (which keeps blind
        obligations fair when players bust) is a known simplification.
        """
        n = len(self.stacks)
        start = self._initial_button if self.button is None else self.button + 1
        for offset in range(n):
            seat = (start + offset) % n
            if self.stacks[seat] > 0:
                return seat
        raise RuntimeError("no seat has chips")  # unreachable: can_start_hand checked

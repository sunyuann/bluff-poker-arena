"""A bot that picks uniformly random legal actions (a baseline and fuzzer)."""

from __future__ import annotations

import random

from backend.bots.base import Bot, Decision
from backend.engine.actions import ActionType
from backend.engine.observation import PlayerObservation


class RandomBot(Bot):
    def __init__(self, name: str = "Random", seed: int | None = None) -> None:
        super().__init__(name)
        self._rng = random.Random(seed)

    def decide(self, observation: PlayerObservation) -> Decision:
        legal = observation.legal
        options: list[ActionType] = []
        if legal.can_fold:
            options.append(ActionType.FOLD)
        options.append(ActionType.CHECK if legal.can_check else ActionType.CALL)
        if legal.raise_type is not None:
            options.append(legal.raise_type)

        choice = self._rng.choice(options)
        if choice in (ActionType.BET, ActionType.RAISE):
            amount = self._rng.randint(legal.min_raise_to, legal.max_raise_to)
            return Decision(choice, amount, reasoning=f"Random pick: {choice} to {amount}.")
        return Decision(choice, reasoning=f"Random pick: {choice}.")

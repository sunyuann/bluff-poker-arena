"""External-Sampling Monte Carlo CFR for abstract heads-up Hold'em.

At each iteration we sample the chance outcomes (cards) once. For the
traversing player we explore every action; for the opponent we sample a single
action from their current regret-matched strategy. This concentrates updates
on the parts of the tree reached by actual play and is the standard way to
scale CFR to large poker games (Lanctot et al.).
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from backend.cfr.game import CHANCE
from backend.cfr.holdem_abs import AbsState, AbstractHoldEm
from backend.cfr.trainer import StrategyStore, regret_match


@dataclass(frozen=True, slots=True)
class TrainProgress:
    iteration: int
    mean_positive_regret: float
    infosets: int
    elapsed_s: float


class ExternalSamplingMCCFR:
    def __init__(self, game: AbstractHoldEm, seed: int = 0) -> None:
        self.game = game
        self.store: StrategyStore[str] = StrategyStore()
        self._rng = random.Random(seed)

    def train(
        self,
        iterations: int,
        *,
        log_every: int = 0,
        on_progress: Callable[[TrainProgress], None] | None = None,
        checkpoint_every: int = 0,
        checkpoint_path: str | None = None,
    ) -> StrategyStore[str]:
        started = time.perf_counter()
        for i in range(1, iterations + 1):
            for player in range(2):
                state = self.game.initial_state()
                self._traverse(state, player)
            self.store.iterations += 1
            if log_every and i % log_every == 0 and on_progress is not None:
                on_progress(
                    TrainProgress(
                        iteration=i,
                        mean_positive_regret=self.store.mean_positive_regret(),
                        infosets=len(self.store.nodes),
                        elapsed_s=time.perf_counter() - started,
                    )
                )
            if checkpoint_every and checkpoint_path and i % checkpoint_every == 0:
                self.store.save(checkpoint_path)
        return self.store

    def _traverse(self, state: AbsState, traverser: int) -> float:
        game = self.game
        if game.is_terminal(state):
            return game.utility(state, traverser)

        player = game.current_player(state)
        if player == CHANCE:
            child = game.sample_chance(state, self._rng)
            return self._traverse(child, traverser)

        actions = game.legal_actions(state)
        if not actions:
            # Defensive: treat as terminal.
            return game.utility(state, traverser) if game.is_terminal(state) else 0.0

        info = game.information_set(state, player)
        node = self.store.get(info, actions)
        strategy = node.current_strategy()

        if player == traverser:
            action_values = [0.0] * len(actions)
            node_value = 0.0
            for i, action in enumerate(actions):
                action_values[i] = self._traverse(game.next_state(state, action), traverser)
                node_value += strategy[i] * action_values[i]
            for i in range(len(actions)):
                node.regret[i] += action_values[i] - node_value
            for i in range(len(actions)):
                node.strategy_sum[i] += strategy[i]
            return node_value

        # Sample a single opponent action.
        action = actions[_sample(strategy, self._rng)]
        return self._traverse(game.next_state(state, action), traverser)


def _sample(probs: list[float], rng: random.Random) -> int:
    pick = rng.random()
    cumulative = 0.0
    for i, prob in enumerate(probs):
        cumulative += prob
        if pick <= cumulative:
            return i
    return len(probs) - 1


def play_action(
    store: StrategyStore[str],
    info_set: str,
    actions: tuple[str, ...],
    rng: random.Random,
) -> str:
    """Sample an action from the average strategy, or uniform if unseen.

    Real tables can offer a slightly different abstract action set than the one
    stored for an infoset (e.g. an extra pot-sized raise). We keep the stored
    probabilities for shared actions and ignore the rest; if nothing overlaps,
    we fall back to uniform.
    """
    node = store.nodes.get(info_set)
    if node is None:
        return actions[_sample(regret_match([0.0] * len(actions)), rng)]
    index = {action: i for i, action in enumerate(node.actions)}
    probs = node.average_strategy()
    trimmed = [probs[index[a]] if a in index else 0.0 for a in actions]
    mass = sum(trimmed)
    if mass <= 0:
        return actions[_sample(regret_match([0.0] * len(actions)), rng)]
    trimmed = [p / mass for p in trimmed]
    return actions[_sample(trimmed, rng)]

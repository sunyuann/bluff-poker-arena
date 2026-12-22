"""Vanilla tabular CFR and a serialisable average-strategy store.

CFR (Zinkevich et al., 2007) walks the game tree and, at each information set,
accumulates *counterfactual regret* for every action. The next iteration plays
proportional to positive regret (regret matching). The *average* strategy
across iterations converges to a Nash equilibrium in two-player zero-sum games.

This module is game-agnostic: it only needs the :class:`~backend.cfr.game.Game`
protocol. Kuhn poker is small enough for full-tree vanilla CFR. Hold'em uses
external-sampling MCCFR in ``mccfr.py``, which shares the same regret tables.
"""

from __future__ import annotations

import gzip
import json
import math
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from backend.cfr.game import CHANCE, Game

InfoSet = TypeVar("InfoSet", bound=Hashable)
Action = TypeVar("Action", bound=Hashable)
State = TypeVar("State")


def regret_match(regrets: Sequence[float]) -> list[float]:
    """Convert cumulative regrets into a probability distribution over actions."""
    positive = [max(r, 0.0) for r in regrets]
    total = sum(positive)
    n = len(regrets)
    if total > 0:
        return [p / total for p in positive]
    return [1.0 / n] * n


@dataclass(slots=True)
class InfoSetStats:
    """Regret and average-strategy accumulators for one information set."""

    actions: tuple[Hashable, ...]
    regret: list[float] = field(default_factory=list)
    strategy_sum: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        n = len(self.actions)
        if not self.regret:
            self.regret = [0.0] * n
        if not self.strategy_sum:
            self.strategy_sum = [0.0] * n

    def current_strategy(self) -> list[float]:
        return regret_match(self.regret)

    def average_strategy(self) -> list[float]:
        total = sum(self.strategy_sum)
        n = len(self.actions)
        if total > 0:
            return [s / total for s in self.strategy_sum]
        return [1.0 / n] * n


class StrategyStore[InfoSet: Hashable]:
    """Maps information sets to accumulated regrets / average strategies."""

    def __init__(self) -> None:
        self.nodes: dict[InfoSet, InfoSetStats] = {}
        self.iterations = 0

    def get(self, info_set: InfoSet, actions: Sequence[Hashable]) -> InfoSetStats:
        node = self.nodes.get(info_set)
        if node is None:
            node = InfoSetStats(tuple(actions))
            self.nodes[info_set] = node
        return node

    def average_profile(self) -> dict[InfoSet, dict[Hashable, float]]:
        """``{info_set: {action: probability}}`` from the average strategy."""
        profile: dict[InfoSet, dict[Hashable, float]] = {}
        for info, node in self.nodes.items():
            probs = node.average_strategy()
            profile[info] = dict(zip(node.actions, probs, strict=True))
        return profile

    def mean_positive_regret(self) -> float:
        """Average positive regret per information set (a crude training signal)."""
        if not self.nodes:
            return 0.0
        total = 0.0
        for node in self.nodes.values():
            total += sum(max(r, 0.0) for r in node.regret) / max(len(node.regret), 1)
        return total / len(self.nodes)

    def save(self, path: Path | str, *, slim: bool = False) -> None:
        """Write the store as JSON.

        ``slim=True`` is for shipping a finished strategy: it drops the regrets (only
        needed to *resume* training) and rounds the average-strategy counts, which
        makes the file several times smaller. A slim file plays identically but can't
        be resumed (load gives it zero regrets).
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        nodes: dict[str, dict[str, Any]] = {}
        for info, node in self.nodes.items():
            entry: dict[str, Any] = {"actions": [_encode_action(a) for a in node.actions]}
            if slim:
                entry["strategy_sum"] = [round(s, 3) for s in node.strategy_sum]
            else:
                entry["regret"] = node.regret
                entry["strategy_sum"] = node.strategy_sum
            nodes[_encode_key(info)] = entry
        payload = {"iterations": self.iterations, "nodes": nodes}
        text = json.dumps(payload, separators=(",", ":"))
        if path.suffix == ".gz":
            path.write_bytes(gzip.compress(text.encode("utf-8"), compresslevel=9))
        else:
            path.write_text(text, encoding="utf-8")

    @classmethod
    def load(cls, path: Path | str) -> StrategyStore[Any]:
        path = Path(path)
        raw = (
            gzip.decompress(path.read_bytes()).decode("utf-8")
            if path.suffix == ".gz"
            else path.read_text(encoding="utf-8")
        )
        payload = json.loads(raw)
        store: StrategyStore[Any] = cls()
        store.iterations = int(payload["iterations"])
        for key, data in payload["nodes"].items():
            actions = tuple(_decode_action(a) for a in data["actions"])
            store.nodes[_decode_key(key)] = InfoSetStats(
                actions=actions,
                regret=list(data.get("regret", [])),
                strategy_sum=list(data["strategy_sum"]),
            )
        return store


def _encode_key(key: Hashable) -> str:
    if isinstance(key, str):
        return key
    if isinstance(key, tuple):
        return json.dumps(list(key), separators=(",", ":"))
    return json.dumps(key, separators=(",", ":"))


def _decode_key(text: str) -> Hashable:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(value, list):
        return tuple(value)
    return value  # type: ignore[no-any-return]


def _encode_action(action: Hashable) -> str | int | float | bool | None:
    if isinstance(action, (str, int, float, bool)) or action is None:
        return action
    return json.dumps(action, separators=(",", ":"))


def _decode_action(value: object) -> Hashable:
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return value
        if isinstance(decoded, list):
            return tuple(decoded)
        return decoded  # type: ignore[no-any-return]
    raise TypeError(f"cannot decode action {value!r}")


class CFRTrainer[State, Action: Hashable, InfoSet: Hashable]:
    """Vanilla counterfactual regret minimization over a full game tree."""

    def __init__(self, game: Game[State, Action, InfoSet]) -> None:
        if game.num_players != 2:
            raise ValueError("vanilla CFR trainer expects a two-player game")
        self.game = game
        self.store: StrategyStore[InfoSet] = StrategyStore()

    def train(self, iterations: int, *, initial_state: State) -> StrategyStore[InfoSet]:
        for _ in range(iterations):
            for player in range(self.game.num_players):
                self._cfr(initial_state, player, 1.0, 1.0)
            self.store.iterations += 1
        return self.store

    def _cfr(self, state: State, traverser: int, pi_i: float, pi_opp: float) -> float:
        game = self.game
        if game.is_terminal(state):
            return game.utility(state, traverser)

        player = game.current_player(state)
        if player == CHANCE:
            total = 0.0
            for action, prob in game.chance_outcomes(state):
                total += prob * self._cfr(game.next_state(state, action), traverser, pi_i, pi_opp)
            return total

        actions = game.legal_actions(state)
        info = game.information_set(state, player)
        node = self.store.get(info, actions)
        strategy = node.current_strategy()

        action_values = [0.0] * len(actions)
        node_value = 0.0
        for i, action in enumerate(actions):
            child = game.next_state(state, action)
            if player == traverser:
                action_values[i] = self._cfr(child, traverser, pi_i * strategy[i], pi_opp)
            else:
                action_values[i] = self._cfr(child, traverser, pi_i, pi_opp * strategy[i])
            node_value += strategy[i] * action_values[i]

        if player == traverser:
            for i in range(len(actions)):
                node.regret[i] += pi_opp * (action_values[i] - node_value)
            for i in range(len(actions)):
                node.strategy_sum[i] += pi_i * strategy[i]
        return node_value


def strategy_l1_distance(
    learned: Mapping[Any, Mapping[Any, float]],
    target: Mapping[Any, Mapping[Any, float]],
) -> float:
    """Mean L1 distance between two strategy profiles over shared info sets."""
    keys = [k for k in target if k in learned]
    if not keys:
        return math.inf
    total = 0.0
    for key in keys:
        actions = set(target[key]) | set(learned[key])
        total += sum(abs(learned[key].get(a, 0.0) - target[key].get(a, 0.0)) for a in actions)
    return total / len(keys)

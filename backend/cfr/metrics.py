"""Exploitability and training-curve helpers for CFR.

Best responses in imperfect-information games must play the *same* action at
every state that shares an information set. We compute a pure BR by iterating
over infosets and evaluating each legal action against the opponent's fixed
average strategy.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Hashable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from backend.cfr.game import CHANCE
from backend.cfr.kuhn import KuhnPoker
from backend.cfr.trainer import CFRTrainer, StrategyStore

Profile = Mapping[Any, Mapping[Any, float]]


class _TreeGame(Protocol):
    """Games that expose ``initial_state`` (Kuhn, abstract Hold'em, …)."""

    @property
    def num_players(self) -> int: ...
    def is_terminal(self, state: Any) -> bool: ...
    def utility(self, state: Any, player: int) -> float: ...
    def current_player(self, state: Any) -> int: ...
    def legal_actions(self, state: Any) -> tuple[Any, ...]: ...
    def next_state(self, state: Any, action: Any) -> Any: ...
    def information_set(self, state: Any, player: int) -> Any: ...
    def chance_outcomes(self, state: Any) -> tuple[tuple[Any, float], ...]: ...
    def initial_state(self) -> Any: ...


@dataclass(frozen=True, slots=True)
class TrainingPoint:
    iteration: int
    exploitability: float
    mean_positive_regret: float
    infosets: int


def _action_prob(
    profile: Profile, info: Hashable, action: Hashable, actions: tuple[Any, ...]
) -> float:
    probs = profile.get(info, {})
    mass = sum(float(probs.get(a, 0.0)) for a in actions)
    if mass <= 0:
        return 1.0 / len(actions)
    return float(probs.get(action, 0.0)) / mass


def _collect_responder_infosets(game: _TreeGame, profile: Profile, responder: int) -> list[Any]:
    ordered: list[Any] = []
    seen: set[Any] = set()

    def walk(state: Any) -> None:
        if game.is_terminal(state):
            return
        player = game.current_player(state)
        if player == CHANCE:
            for action, _prob in game.chance_outcomes(state):
                walk(game.next_state(state, action))
            return
        actions = game.legal_actions(state)
        info = game.information_set(state, player)
        if player == responder:
            if info not in seen:
                seen.add(info)
                ordered.append(info)
            for action in actions:
                walk(game.next_state(state, action))
        else:
            for action in actions:
                walk(game.next_state(state, action))

    walk(game.initial_state())
    return ordered


def _legal_at_infoset(game: _TreeGame, responder: int, info_target: Any) -> tuple[Any, ...]:
    found: tuple[Any, ...] = ()

    def walk(state: Any) -> bool:
        nonlocal found
        if game.is_terminal(state):
            return False
        player = game.current_player(state)
        if player == CHANCE:
            for action, _prob in game.chance_outcomes(state):
                if walk(game.next_state(state, action)):
                    return True
            return False
        actions = game.legal_actions(state)
        info = game.information_set(state, player)
        if player == responder and info == info_target:
            found = actions
            return True
        return any(walk(game.next_state(state, action)) for action in actions)

    walk(game.initial_state())
    return found


def _ev_with_br(
    game: _TreeGame,
    profile: Profile,
    responder: int,
    br_action: Mapping[Any, Any],
    *,
    override_info: Any | None = None,
    override_action: Any | None = None,
) -> float:
    """Expected utility for ``responder`` under a pure BR (+ optional one-infoset override)."""

    def walk(state: Any) -> float:
        if game.is_terminal(state):
            return game.utility(state, responder)
        player = game.current_player(state)
        if player == CHANCE:
            return sum(
                prob * walk(game.next_state(state, action))
                for action, prob in game.chance_outcomes(state)
            )
        actions = game.legal_actions(state)
        info = game.information_set(state, player)
        if player == responder:
            if info == override_info and override_action is not None:
                chosen = override_action
            else:
                chosen = br_action.get(info)
            if chosen is None or chosen not in actions:
                return sum(walk(game.next_state(state, a)) for a in actions) / len(actions)
            return walk(game.next_state(state, chosen))
        return sum(
            _action_prob(profile, info, a, actions) * walk(game.next_state(state, a))
            for a in actions
        )

    return walk(game.initial_state())


def best_response_value(
    game: _TreeGame,
    profile: Profile,
    *,
    responder: int,
) -> float:
    """Value to ``responder`` of a pure best response against ``profile``."""
    infosets = _collect_responder_infosets(game, profile, responder)
    br_action: dict[Any, Any] = {}

    for _ in range(12):
        changed = False
        for info in infosets:
            legal = _legal_at_infoset(game, responder, info)
            if not legal:
                continue
            best = max(
                legal,
                key=lambda action: _ev_with_br(
                    game,
                    profile,
                    responder,
                    br_action,
                    override_info=info,
                    override_action=action,
                ),
            )
            if br_action.get(info) != best:
                br_action[info] = best
                changed = True
        if not changed:
            break

    return _ev_with_br(game, profile, responder, br_action)


def exploitability(game: _TreeGame, profile: Profile) -> float:
    """Average of both players' best-response values (zero-sum exploitability)."""
    if game.num_players != 2:
        raise ValueError("exploitability helper expects a two-player game")
    v0 = best_response_value(game, profile, responder=0)
    v1 = best_response_value(game, profile, responder=1)
    # BR values cannot undercut the game value against a fixed opponent in
    # theory; clamp tiny negatives from float noise.
    return max(0.0, 0.5 * (v0 + v1))


def kuhn_training_curve(
    iterations: int,
    *,
    log_every: int = 50,
    on_point: Callable[[TrainingPoint], None] | None = None,
) -> list[TrainingPoint]:
    """Train vanilla CFR on Kuhn and sample exploitability along the way."""
    game = KuhnPoker()
    trainer = CFRTrainer(game)
    points: list[TrainingPoint] = []
    initial = game.initial_state()
    for i in range(1, iterations + 1):
        for player in range(game.num_players):
            trainer._cfr(initial, player, 1.0, 1.0)
        trainer.store.iterations = i
        if i % log_every == 0 or i == iterations:
            profile = trainer.store.average_profile()
            point = TrainingPoint(
                iteration=i,
                exploitability=exploitability(game, profile),
                mean_positive_regret=trainer.store.mean_positive_regret(),
                infosets=len(trainer.store.nodes),
            )
            points.append(point)
            if on_point is not None:
                on_point(point)
    return points


def save_training_metrics(points: list[TrainingPoint], path: Path | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "game": "kuhn",
        "metric": "exploitability",
        "points": [asdict(p) for p in points],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_training_metrics(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


DEFAULT_METRICS_PATH = Path(__file__).resolve().parent / "training_metrics.json"


def ensure_default_kuhn_metrics(
    path: Path | str = DEFAULT_METRICS_PATH,
    *,
    iterations: int = 2_000,
    log_every: int = 100,
) -> dict[str, Any]:
    """Load shipped metrics, or generate a Kuhn exploitability curve on first use."""
    path = Path(path)
    if path.exists():
        return load_training_metrics(path)
    points = kuhn_training_curve(iterations, log_every=log_every)
    save_training_metrics(points, path)
    return load_training_metrics(path)


def store_exploitability(store: StrategyStore[Hashable], game: KuhnPoker | None = None) -> float:
    game = game or KuhnPoker()
    return exploitability(game, store.average_profile())

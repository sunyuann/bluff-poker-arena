from __future__ import annotations

import copy

from backend.cfr.parallel import merge_stores, train_parallel
from backend.cfr.trainer import InfoSetStats, StrategyStore


def _store(**nodes: tuple[list[float], list[float]]) -> StrategyStore[str]:
    store: StrategyStore[str] = StrategyStore()
    for key, (regret, strat) in nodes.items():
        store.nodes[key] = InfoSetStats(("a", "b"), list(regret), list(strat))
    return store


def test_merge_adds_each_workers_change_once() -> None:
    base = _store(x=([1.0, 2.0], [3.0, 4.0]))
    w1 = copy.deepcopy(base)
    w2 = copy.deepcopy(base)
    w1.nodes["x"].regret[0] += 5.0  # worker 1 learned +5 on action a
    w2.nodes["x"].regret[0] += 2.0
    w2.nodes["x"].strategy_sum[1] += 10.0

    merge_stores(base, [w1, w2])

    assert base.nodes["x"].regret == [1.0 + 5.0 + 2.0, 2.0]
    assert base.nodes["x"].strategy_sum == [3.0, 4.0 + 10.0]


def test_merge_adds_info_sets_only_some_workers_found() -> None:
    base = _store(x=([0.0, 0.0], [1.0, 1.0]))
    w1 = copy.deepcopy(base)
    w2 = copy.deepcopy(base)
    w1.nodes["new"] = InfoSetStats(("a", "b"), [1.0, 0.0], [2.0, 0.0])
    w2.nodes["new"] = InfoSetStats(("a", "b"), [0.5, 0.0], [1.0, 1.0])

    merge_stores(base, [w1, w2])

    assert base.nodes["new"].regret == [1.5, 0.0]
    assert base.nodes["new"].strategy_sum == [3.0, 1.0]
    assert base.nodes["x"].strategy_sum == [1.0, 1.0]  # untouched info set unchanged


def test_merge_with_one_worker_is_identity() -> None:
    base = _store(x=([1.0, 2.0], [3.0, 4.0]))
    worker = copy.deepcopy(base)
    worker.nodes["x"].regret[1] = 9.0
    merge_stores(base, [worker])
    assert base.nodes["x"].regret == [1.0, 9.0]


def test_parallel_training_smoke() -> None:
    seen: list[int] = []
    store = train_parallel(
        stack=20,
        rounds=2,
        iterations_per_worker=3,
        workers=2,
        seed=1,
        on_round=lambda progress, _store: seen.append(progress.iterations),
    )
    assert seen == [6, 12]
    assert store.iterations == 12
    assert len(store.nodes) > 0

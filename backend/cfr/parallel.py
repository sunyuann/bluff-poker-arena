"""Data-parallel MCCFR: several workers train from one snapshot, then merge.

Each round every worker starts from the same strategy store, runs a batch of
external-sampling iterations with its own random seed, and returns its updated
store. The parent folds the workers' *changes* back into the shared store::

    merged = base + sum(worker - base)

Regrets and average-strategy sums are both additive, so this is the usual
"embarrassingly parallel" approximation to running all iterations in one
process. It costs a little statistical efficiency per iteration and buys a
near-linear speed-up in wall-clock time.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
from backend.cfr.mccfr import ExternalSamplingMCCFR
from backend.cfr.trainer import InfoSetStats, StrategyStore


def merge_stores(
    base: StrategyStore[str], workers: Sequence[StrategyStore[str]]
) -> StrategyStore[str]:
    """Fold worker stores (each derived from ``base``) into ``base`` in place."""
    count = len(workers)
    if count == 0:
        return base

    regret: dict[str, list[float]] = {}
    strat: dict[str, list[float]] = {}
    actions: dict[str, tuple[object, ...]] = {}
    for store in workers:
        for key, node in store.nodes.items():
            if key not in actions:
                actions[key] = tuple(node.actions)
                regret[key] = list(node.regret)
                strat[key] = list(node.strategy_sum)
                continue
            if tuple(node.actions) != actions[key]:
                continue  # same info set seen with a different action menu; keep the first
            r, s = regret[key], strat[key]
            for i, (nr, ns) in enumerate(zip(node.regret, node.strategy_sum, strict=True)):
                r[i] += nr
                s[i] += ns

    for key, node in base.nodes.items():
        if key not in actions or tuple(node.actions) != actions[key]:
            continue
        r, s = regret[key], strat[key]
        for i in range(len(r)):
            r[i] -= (count - 1) * node.regret[i]
            s[i] -= (count - 1) * node.strategy_sum[i]

    for key, acts in actions.items():
        base.nodes[key] = InfoSetStats(acts, regret[key], strat[key])
    return base


@dataclass(frozen=True, slots=True)
class _Job:
    stack: int
    seed: int
    iterations: int
    base: StrategyStore[str]


def _run_job(job: _Job) -> StrategyStore[str]:
    game = AbstractHoldEm(HoldEmConfig(starting_stack=job.stack), seed=job.seed)
    trainer = ExternalSamplingMCCFR(game, seed=job.seed)
    trainer.store = job.base
    trainer.train(job.iterations)
    return trainer.store


@dataclass(frozen=True, slots=True)
class RoundProgress:
    round: int
    iterations: int
    infosets: int
    mean_positive_regret: float
    elapsed_s: float


def train_parallel(
    *,
    stack: int,
    rounds: int,
    iterations_per_worker: int,
    workers: int,
    seed: int = 0,
    store: StrategyStore[str] | None = None,
    on_round: Callable[[RoundProgress, StrategyStore[str]], None] | None = None,
) -> StrategyStore[str]:
    """Run ``rounds`` of ``workers`` x ``iterations_per_worker`` MCCFR iterations."""
    base: StrategyStore[str] = store if store is not None else StrategyStore()
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for round_no in range(1, rounds + 1):
            jobs = [
                _Job(
                    stack=stack,
                    seed=seed * 1_000_003 + round_no * 997 + w,
                    iterations=iterations_per_worker,
                    base=base,
                )
                for w in range(workers)
            ]
            results = list(pool.map(_run_job, jobs))
            merge_stores(base, results)
            base.iterations += workers * iterations_per_worker
            if on_round is not None:
                on_round(
                    RoundProgress(
                        round=round_no,
                        iterations=base.iterations,
                        infosets=len(base.nodes),
                        mean_positive_regret=base.mean_positive_regret(),
                        elapsed_s=time.perf_counter() - started,
                    ),
                    base,
                )
    return base

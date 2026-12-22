"""Statistically honest bot benchmarking: duplicate poker, CIs and Elo.

Poker has huge luck variance, so "bot A won 800 chips" proves nothing. Three
standard fixes are combined here:

* **Duplicate deals.** Every deal is played twice with the two bots swapping
  seats, so both get the same cards. Card luck cancels; only skill is left.
* **Confidence intervals.** Per-deal results are paired, so the 95% interval of
  the mean is exact for the sample (``mean ± 1.96·SE``), reported in bb/100.
* **Bradley-Terry / Elo.** Chip flow between each pair (big blinds won in deals
  a bot won vs. lost in deals it lost) is fit to a single rating per bot with
  the MM algorithm, plus a bootstrap interval. Weighting by chips rather than
  counting deals matters: a tight bot loses many tiny pots and wins the big
  ones, and a plain win/loss count would rank it backwards.

``worst_matchup`` is an empirical *lower bound on exploitability within the
pool*: the most a bot loses per 100 hands to the best counter-strategy we
actually have. (A true best response is intractable for full Hold'em.)
"""

from __future__ import annotations

import json
import math
import random
import statistics
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

from backend.arena.match import Match, MatchConfig
from backend.bots.registry import create_bot
from backend.engine.events import Event, HandEnded

DEFAULT_KINDS: tuple[str, ...] = (
    "random",
    "rule",
    "montecarlo",
    "vince",
    "margaret",
    "kai",
    "professor",
)
RESULTS_PATH = Path(__file__).with_name("benchmark_results.json")
Z95 = 1.96


@dataclass(slots=True)
class Matchup:
    """Duplicate result of ``a`` vs ``b`` (from ``a``'s point of view)."""

    a: str
    b: str
    deals: int
    pair_bb: list[float] = field(repr=False)  # mean bb per deal across both seatings
    bb_per_100: float = 0.0
    ci95: float = 0.0
    wins: int = 0
    ties: int = 0
    losses: int = 0
    seconds: float = 0.0

    def finish(self) -> Matchup:
        n = len(self.pair_bb)
        mean = statistics.fmean(self.pair_bb) if n else 0.0
        sd = statistics.stdev(self.pair_bb) if n > 1 else 0.0
        self.bb_per_100 = round(mean * 100, 2)
        self.ci95 = round(Z95 * sd / math.sqrt(n) * 100, 2) if n > 1 else 0.0
        self.wins = sum(1 for x in self.pair_bb if x > 1e-9)
        self.losses = sum(1 for x in self.pair_bb if x < -1e-9)
        self.ties = n - self.wins - self.losses
        return self


def _collect_nets(sink: list[tuple[int, ...]]) -> Callable[[Event], None]:
    def listener(event: Event) -> None:
        if isinstance(event, HandEnded):
            sink.append(event.net)

    return listener


def duplicate_match(
    kind_a: str,
    kind_b: str,
    deals: int,
    *,
    seed: int = 0,
    stack: int = 10_000,
    big_blind: int = 100,
) -> Matchup:
    """Play ``deals`` duplicate pairs of ``kind_a`` vs ``kind_b`` heads-up."""
    started = time.perf_counter()
    cfg = MatchConfig(
        starting_stack=stack,
        small_blind=big_blind // 2,
        big_blind=big_blind,
        seed=seed,
        reset_stacks=True,
    )
    nets_ab: list[tuple[int, ...]] = []
    Match(
        [create_bot(kind_a, "A", seed=seed * 7 + 1), create_bot(kind_b, "B", seed=seed * 7 + 2)],
        cfg,
        listeners=[_collect_nets(nets_ab)],
    ).run(deals)
    nets_ba: list[tuple[int, ...]] = []
    Match(
        [create_bot(kind_b, "B", seed=seed * 7 + 2), create_bot(kind_a, "A", seed=seed * 7 + 1)],
        cfg,
        listeners=[_collect_nets(nets_ba)],
    ).run(deals)
    n = min(len(nets_ab), len(nets_ba))
    pair_bb = [(nets_ab[i][0] + nets_ba[i][1]) / (2 * big_blind) for i in range(n)]
    result = Matchup(kind_a, kind_b, n, pair_bb)
    result.seconds = round(time.perf_counter() - started, 2)
    return result.finish()


def _pair_job(args: tuple[str, str, int, int, int, int]) -> Matchup:
    a, b, deals, seed, stack, bb = args
    return duplicate_match(a, b, deals, seed=seed, stack=stack, big_blind=bb)


# ------------------------------------------------------------------- Elo


def _bradley_terry(
    kinds: Sequence[str],
    scores: dict[tuple[str, str], tuple[float, float]],
    *,
    prior: float = 1.0,
    iterations: int = 300,
) -> dict[str, float]:
    """MM algorithm. ``scores[(a, b)] = (a's weighted wins, b's weighted wins)``."""
    strength = dict.fromkeys(kinds, 1.0)
    totals: dict[str, float] = dict.fromkeys(kinds, 0.0)
    games: dict[tuple[str, str], float] = {}
    for (a, b), (wa, wb) in scores.items():
        # Laplace-style pseudo-games keep unbeaten bots' ratings finite.
        wa += prior
        wb += prior
        totals[a] += wa
        totals[b] += wb
        games[(a, b)] = wa + wb
    for _ in range(iterations):
        nxt: dict[str, float] = {}
        for k in kinds:
            denom = 0.0
            for (a, b), n in games.items():
                if k in (a, b):
                    denom += n / (strength[a] + strength[b])
            nxt[k] = totals[k] / denom if denom > 0 else strength[k]
        norm = math.exp(statistics.fmean(math.log(v) for v in nxt.values()))
        strength = {k: v / norm for k, v in nxt.items()}
    return {k: 1500.0 + 400.0 * math.log10(v) for k, v in strength.items()}


def _scores(matchups: Sequence[Matchup]) -> dict[tuple[str, str], tuple[float, float]]:
    """Big blinds ``a`` won in deals it won vs. big blinds ``b`` won in the rest."""
    return {
        (m.a, m.b): (
            sum(x for x in m.pair_bb if x > 0),
            sum(-x for x in m.pair_bb if x < 0),
        )
        for m in matchups
    }


def elo_ratings(
    kinds: Sequence[str],
    matchups: Sequence[Matchup],
    *,
    bootstrap: int = 120,
    seed: int = 0,
) -> dict[str, dict[str, float]]:
    """Elo per bot with a 95% bootstrap interval (resampling deals)."""
    point = _bradley_terry(kinds, _scores(matchups))
    rng = random.Random(seed)
    samples: dict[str, list[float]] = {k: [] for k in kinds}
    for _ in range(bootstrap):
        resampled: list[Matchup] = []
        for m in matchups:
            n = len(m.pair_bb)
            draw = [m.pair_bb[rng.randrange(n)] for _ in range(n)] if n else []
            resampled.append(Matchup(m.a, m.b, n, draw).finish())
        fit = _bradley_terry(kinds, _scores(resampled), iterations=120)
        for k in kinds:
            samples[k].append(fit[k])
    out: dict[str, dict[str, float]] = {}
    for k in kinds:
        vals = sorted(samples[k])
        lo = vals[int(0.025 * (len(vals) - 1))] if vals else point[k]
        hi = vals[int(0.975 * (len(vals) - 1))] if vals else point[k]
        out[k] = {"elo": round(point[k], 1), "lo": round(lo, 1), "hi": round(hi, 1)}
    return out


# ---------------------------------------------------------------- report


@dataclass(slots=True)
class BenchmarkReport:
    kinds: list[str]
    deals: int
    seed: int
    stack: int
    big_blind: int
    created_at: float
    seconds: float
    matchups: list[dict[str, Any]]
    ratings: dict[str, dict[str, float]]
    worst_matchup: dict[str, dict[str, Any]]

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _matchup_dict(m: Matchup) -> dict[str, Any]:
    return {
        "a": m.a,
        "b": m.b,
        "deals": m.deals,
        "bb_per_100": m.bb_per_100,
        "ci95": m.ci95,
        "wins": m.wins,
        "ties": m.ties,
        "losses": m.losses,
        "seconds": m.seconds,
    }


def _worst(kinds: Sequence[str], matchups: Sequence[Matchup]) -> dict[str, dict[str, Any]]:
    worst: dict[str, dict[str, Any]] = {}
    for k in kinds:
        results: list[tuple[float, float, str]] = []
        for m in matchups:
            if m.a == k:
                results.append((m.bb_per_100, m.ci95, m.b))
            elif m.b == k:
                results.append((-m.bb_per_100, m.ci95, m.a))
        if results:
            bb, ci, foe = min(results)
            worst[k] = {"bb_per_100": bb, "ci95": ci, "vs": foe}
    return worst


def run_benchmark(
    kinds: Sequence[str] = DEFAULT_KINDS,
    *,
    deals: int = 24,
    seed: int = 1,
    stack: int = 10_000,
    big_blind: int = 100,
    workers: int = 1,
    on_progress: Callable[[int, int], None] | None = None,
) -> BenchmarkReport:
    """Round-robin duplicate tournament over ``kinds`` (heads-up pairs)."""
    if len(kinds) < 2:
        raise ValueError("need at least two bots")
    started = time.perf_counter()
    pairs = list(combinations(kinds, 2))
    jobs = [(a, b, deals, seed + i, stack, big_blind) for i, (a, b) in enumerate(pairs)]
    matchups: list[Matchup] = []
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for done, result in enumerate(pool.map(_pair_job, jobs), start=1):
                matchups.append(result)
                if on_progress:
                    on_progress(done, len(jobs))
    else:
        for done, job in enumerate(jobs, start=1):
            matchups.append(_pair_job(job))
            if on_progress:
                on_progress(done, len(jobs))
    ratings = elo_ratings(kinds, matchups, seed=seed)
    return BenchmarkReport(
        kinds=list(kinds),
        deals=deals,
        seed=seed,
        stack=stack,
        big_blind=big_blind,
        created_at=time.time(),
        seconds=round(time.perf_counter() - started, 1),
        matchups=[_matchup_dict(m) for m in matchups],
        ratings=ratings,
        worst_matchup=_worst(kinds, matchups),
    )


def save_report(report: BenchmarkReport, path: Path | str = RESULTS_PATH) -> None:
    Path(path).write_text(json.dumps(report.to_json(), indent=2), encoding="utf-8")


def load_report(path: Path | str = RESULTS_PATH) -> dict[str, Any] | None:
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))  # type: ignore[no-any-return]

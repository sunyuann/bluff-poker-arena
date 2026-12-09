"""Benchmark the Monte Carlo equity helper, optionally under cProfile.

uv run python -m backend.scripts.bench_equity
uv run python -m backend.scripts.bench_equity --profile
"""

from __future__ import annotations

import argparse
import cProfile
import pstats
import time

from backend.bots.equity import estimate_equity
from backend.engine.cards import parse_cards

# (label, hole, board, opponents) for the situations a bot meets most often.
SCENARIOS = [
    ("preflop, 1 opponent", "Kc Qc", "", 1),
    ("flop, 1 opponent", "Kc Qc", "Jc 7d 2s", 1),
    ("turn, 3 opponents", "Kc Qc", "Jc 7d 2s 9h", 3),
]


def run(iterations: int) -> None:
    for label, hole, board, opponents in SCENARIOS:
        cards, board_cards = parse_cards(hole), parse_cards(board)
        estimate_equity(cards, board_cards, opponents=opponents, iterations=500, seed=0)  # warm-up
        # The machine is noisy, so report the best of three runs.
        elapsed = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            estimate = estimate_equity(
                cards, board_cards, opponents=opponents, iterations=iterations, seed=1
            )
            elapsed = min(elapsed, time.perf_counter() - start)
        print(
            f"{label:<22} {iterations / elapsed:>10,.0f} iterations/s   "
            f"equity {estimate.equity:.3f} ± {2 * estimate.std_error:.3f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=50_000)
    parser.add_argument("--profile", action="store_true", help="show the top cProfile entries")
    args = parser.parse_args()

    if args.profile:
        profiler = cProfile.Profile()
        profiler.enable()
        run(args.iterations)
        profiler.disable()
        pstats.Stats(profiler).sort_stats("tottime").print_stats(8)
    else:
        run(args.iterations)


if __name__ == "__main__":
    main()

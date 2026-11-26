"""Benchmark the hand evaluator.

Usage: ``uv run python -m backend.scripts.bench_evaluator --hands 1000000``
"""

from __future__ import annotations

import argparse
import random
import time

from backend.engine.evaluator import evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hands", type=int, default=1_000_000)
    parser.add_argument("--cards", type=int, default=7, choices=(5, 6, 7))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    deck = list(range(52))
    hands = [rng.sample(deck, args.cards) for _ in range(args.hands)]

    # Warm-up pass fills the memo for non-flush rank patterns so we time steady state.
    for hand in hands:
        evaluate(hand)

    best = float("inf")
    for _ in range(args.repeats):
        start = time.perf_counter()
        for hand in hands:
            evaluate(hand)
        best = min(best, time.perf_counter() - start)

    print(
        f"{args.hands:,} random {args.cards}-card hands: best of {args.repeats} = {best:.3f}s "
        f"-> {args.hands / best:,.0f} hands/second"
    )


if __name__ == "__main__":
    main()

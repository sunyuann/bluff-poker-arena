"""Run the duplicate-deal benchmark and save ``backend/arena/benchmark_results.json``.

uv run python -m backend.scripts.run_benchmark --deals 60 --workers 4
"""

from __future__ import annotations

import argparse

from backend.arena.benchmark import DEFAULT_KINDS, RESULTS_PATH, run_benchmark, save_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deals", type=int, default=40, help="duplicate deals per pairing")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bots", default=",".join(DEFAULT_KINDS))
    args = parser.parse_args(argv)

    kinds = [k.strip() for k in args.bots.split(",") if k.strip()]
    report = run_benchmark(
        kinds,
        deals=args.deals,
        seed=args.seed,
        workers=args.workers,
        on_progress=lambda done, total: print(f"  pair {done}/{total}", flush=True),
    )
    save_report(report)
    print(f"saved {RESULTS_PATH} in {report.seconds}s")
    for kind, row in sorted(report.ratings.items(), key=lambda kv: -kv[1]["elo"]):
        print(f"{kind:12s} Elo {row['elo']:7.1f}  [{row['lo']:.0f}, {row['hi']:.0f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

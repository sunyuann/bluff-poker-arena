"""Train an abstract heads-up Hold'em strategy with external-sampling MCCFR.

Examples::

    uv run python -m backend.scripts.train_cfr --iterations 10000
    uv run python -m backend.scripts.train_cfr --iterations 100000 --checkpoint-every 10000
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.cfr.abstraction import build_preflop_bucket_table, save_preflop_table
from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
from backend.cfr.mccfr import ExternalSamplingMCCFR, TrainProgress
from backend.cfr.parallel import RoundProgress, train_parallel
from backend.cfr.trainer import StrategyStore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=10_000)
    parser.add_argument("--stack", type=int, default=20, help="starting stack in chips (BB=2)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--log-every", type=int, default=1_000)
    parser.add_argument("--checkpoint-every", type=int, default=5_000)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("backend/cfr/strategies/professor.json.gz"),
        help="where to write the final average strategy",
    )
    parser.add_argument(
        "--metrics-out",
        type=Path,
        default=Path("backend/cfr/mccfr_training_metrics.json"),
        help="training diagnostic curve (mean positive regret; not exact exploitability)",
    )
    parser.add_argument(
        "--rebuild-preflop-buckets",
        action="store_true",
        help="recompute the preflop equity-bucket table before training",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="train in parallel across this many processes (merged after every round)",
    )
    parser.add_argument(
        "--round-iters",
        type=int,
        default=250,
        help="iterations each worker runs between merges (parallel mode)",
    )
    parser.add_argument(
        "--slim",
        action="store_true",
        help="write --out without regrets (small, plays the same); the full "
        "<out>.ckpt.json is what you --resume from",
    )
    parser.add_argument(
        "--resume",
        type=Path,
        default=None,
        help="continue training from a saved strategy file",
    )
    args = parser.parse_args()

    if args.rebuild_preflop_buckets or not Path("backend/cfr/preflop_buckets.json").exists():
        print("Building preflop bucket table...")
        table = build_preflop_bucket_table(iterations=2_000, seed=args.seed)
        save_preflop_table(table)
        print(f"  {len(table)} hands -> {max(table.values()) + 1} buckets")

    metric_points: list[dict[str, float | int | None]] = []
    resumed = StrategyStore.load(args.resume) if args.resume else None
    if args.workers > 1:
        _train_parallel(args, resumed, metric_points)
        return

    game = AbstractHoldEm(HoldEmConfig(starting_stack=args.stack), seed=args.seed)
    trainer = ExternalSamplingMCCFR(game, seed=args.seed)
    if resumed is not None:
        trainer.store = resumed

    def log(progress: TrainProgress) -> None:
        print(
            f"iter {progress.iteration:>8,}  "
            f"infosets {progress.infosets:>7,}  "
            f"mean+regret {progress.mean_positive_regret:.4f}  "
            f"({progress.elapsed_s:.1f}s)"
        )
        metric_points.append(
            {
                "iteration": progress.iteration,
                "exploitability": None,
                "mean_positive_regret": progress.mean_positive_regret,
                "infosets": progress.infosets,
            }
        )

    print(f"Training MCCFR for {args.iterations:,} iterations (stack={args.stack})...")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    store = trainer.train(
        args.iterations,
        log_every=args.log_every,
        on_progress=log,
        checkpoint_every=args.checkpoint_every,
        checkpoint_path=str(_ckpt_path(args.out)),
    )
    if args.slim:
        store.save(_ckpt_path(args.out))  # full copy to resume from
    store.save(args.out, slim=args.slim)
    args.metrics_out.write_text(
        json.dumps(
            {
                "game": "abstract_holdem",
                "metric": "mean_positive_regret",
                "points": metric_points,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {args.out} ({len(store.nodes):,} infosets, {store.iterations:,} iterations)")
    print(f"Wrote {args.metrics_out}")


def _ckpt_path(out: Path) -> Path:
    """Where the full (resumable) copy lives, e.g. professor.json.gz -> professor.ckpt.json."""
    name = out.name.removesuffix(".gz").removesuffix(".json")
    return out.with_name(f"{name}.ckpt.json")


def _train_parallel(
    args: argparse.Namespace,
    resumed: StrategyStore[str] | None,
    metric_points: list[dict[str, float | int | None]],
) -> None:
    per_round = args.workers * args.round_iters
    rounds = max(1, -(-args.iterations // per_round))
    print(
        f"Training MCCFR on {args.workers} workers: {rounds} rounds x {per_round:,} iterations "
        f"(stack={args.stack})..."
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)

    def on_round(progress: RoundProgress, store: StrategyStore[str]) -> None:
        print(
            f"round {progress.round:>4}  iter {progress.iterations:>9,}  "
            f"infosets {progress.infosets:>8,}  mean+regret {progress.mean_positive_regret:.4f}  "
            f"({progress.elapsed_s:.0f}s)",
            flush=True,
        )
        metric_points.append(
            {
                "iteration": progress.iterations,
                "exploitability": None,
                "mean_positive_regret": progress.mean_positive_regret,
                "infosets": progress.infosets,
            }
        )
        if progress.round % 5 == 0:
            store.save(_ckpt_path(args.out))

    store = train_parallel(
        stack=args.stack,
        rounds=rounds,
        iterations_per_worker=args.round_iters,
        workers=args.workers,
        seed=args.seed,
        store=resumed,
        on_round=on_round,
    )
    if args.slim:
        store.save(_ckpt_path(args.out))  # full copy to resume from
    store.save(args.out, slim=args.slim)
    args.metrics_out.write_text(
        json.dumps(
            {"game": "abstract_holdem", "metric": "mean_positive_regret", "points": metric_points},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {args.out} ({len(store.nodes):,} infosets, {store.iterations:,} iterations)")


if __name__ == "__main__":
    main()

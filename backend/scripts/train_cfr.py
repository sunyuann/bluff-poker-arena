"""Train an abstract heads-up Hold'em strategy with external-sampling MCCFR.

Examples::

    uv run python -m backend.scripts.train_cfr --iterations 10000
    uv run python -m backend.scripts.train_cfr --iterations 100000 --checkpoint-every 10000
"""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.cfr.abstraction import build_preflop_bucket_table, save_preflop_table
from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
from backend.cfr.mccfr import ExternalSamplingMCCFR, TrainProgress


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
        default=Path("backend/cfr/strategies/professor.json"),
        help="where to write the final average strategy",
    )
    parser.add_argument(
        "--rebuild-preflop-buckets",
        action="store_true",
        help="recompute the preflop equity-bucket table before training",
    )
    args = parser.parse_args()

    if args.rebuild_preflop_buckets or not Path("backend/cfr/preflop_buckets.json").exists():
        print("Building preflop bucket table...")
        table = build_preflop_bucket_table(iterations=2_000, seed=args.seed)
        save_preflop_table(table)
        print(f"  {len(table)} hands -> {max(table.values()) + 1} buckets")

    game = AbstractHoldEm(HoldEmConfig(starting_stack=args.stack), seed=args.seed)
    trainer = ExternalSamplingMCCFR(game, seed=args.seed)

    def log(progress: TrainProgress) -> None:
        print(
            f"iter {progress.iteration:>8,}  "
            f"infosets {progress.infosets:>7,}  "
            f"mean+regret {progress.mean_positive_regret:.4f}  "
            f"({progress.elapsed_s:.1f}s)"
        )

    print(f"Training MCCFR for {args.iterations:,} iterations (stack={args.stack})...")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    store = trainer.train(
        args.iterations,
        log_every=args.log_every,
        on_progress=log,
        checkpoint_every=args.checkpoint_every,
        checkpoint_path=str(args.out.with_suffix(".ckpt.json")),
    )
    store.save(args.out)
    print(f"Wrote {args.out} ({len(store.nodes):,} infosets, {store.iterations:,} iterations)")


if __name__ == "__main__":
    main()

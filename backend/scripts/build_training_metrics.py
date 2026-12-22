"""Generate ``backend/cfr/training_metrics.json`` (Kuhn exploitability curve).

Example::

    uv run python -m backend.scripts.build_training_metrics --iterations 3000
"""

from __future__ import annotations

import argparse

from backend.cfr.metrics import DEFAULT_METRICS_PATH, kuhn_training_curve, save_training_metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=3_000)
    parser.add_argument("--log-every", type=int, default=100)
    parser.add_argument("--out", type=str, default=str(DEFAULT_METRICS_PATH))
    args = parser.parse_args()

    print(f"Training Kuhn CFR for {args.iterations:,} iterations...")
    points = kuhn_training_curve(
        args.iterations,
        log_every=args.log_every,
        on_point=lambda p: print(
            f"iter {p.iteration:>6,}  exploitability {p.exploitability:.6f}  "
            f"mean+regret {p.mean_positive_regret:.4f}  infosets {p.infosets}"
        ),
    )
    save_training_metrics(points, args.out)
    print(f"Wrote {args.out} ({len(points)} points)")


if __name__ == "__main__":
    main()

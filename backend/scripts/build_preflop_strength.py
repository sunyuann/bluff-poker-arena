"""Build ``backend/engine/preflop_strength.json``: equity vs a random hand per class.

Used by the range tracker to rank the 169 starting-hand classes. Run once::

    uv run python -m backend.scripts.build_preflop_strength
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.bots.equity import estimate_equity
from backend.cfr.abstraction import _all_canonical_holes

OUT = Path(__file__).resolve().parents[1] / "engine" / "preflop_strength.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=6_000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)

    table: dict[str, float] = {}
    for c0, c1, label in _all_canonical_holes():
        est = estimate_equity((c0, c1), opponents=1, iterations=args.iterations, seed=args.seed)
        table[label] = round(est.equity, 4)
    OUT.write_text(json.dumps(table, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(table)} classes to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

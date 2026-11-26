"""Run N hands between bots and print the results.

Examples::

    uv run python -m backend.cli --hands 1000 --bots rule,random,rule
    uv run python -m backend.cli --hands 3 --bots rule,random --verbose
    uv run python -m backend.cli --hands 5000 --bots rule,random --freezeout
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence

from backend.arena.hand_log import HandLogFormatter
from backend.arena.match import EventListener, Match, MatchConfig, MatchResult
from backend.bots.registry import BOT_TYPES, create_bot
from backend.engine.events import Event


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a match between poker bots.")
    parser.add_argument("--hands", type=int, default=1000, help="number of hands (default 1000)")
    parser.add_argument(
        "--bots",
        default="rule,random",
        help=f"comma-separated bot types, 2-10 seats (available: {', '.join(sorted(BOT_TYPES))})",
    )
    parser.add_argument("--seed", type=int, default=0, help="master seed (default 0)")
    parser.add_argument("--stack", type=int, default=10_000, help="starting stack")
    parser.add_argument("--blinds", default="50/100", help="small/big blind (default 50/100)")
    parser.add_argument(
        "--freezeout",
        action="store_true",
        help="keep stacks between hands and stop when one player has all the chips",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="print every hand")
    parser.add_argument("--no-reasoning", action="store_true", help="hide bot reasoning")
    args = parser.parse_args(argv)

    kinds = [k.strip() for k in args.bots.split(",") if k.strip()]
    if not 2 <= len(kinds) <= 10:
        parser.error("need between 2 and 10 bots")
    args.bot_kinds = kinds
    try:
        small, big = (int(x) for x in args.blinds.split("/"))
    except ValueError:
        parser.error("--blinds must look like 50/100")
    args.small_blind, args.big_blind = small, big
    return args


def format_results(result: MatchResult, elapsed: float) -> str:
    cfg = result.config
    hands = result.hands_played
    rate = hands / elapsed if elapsed > 0 else float("inf")
    lines = [
        f"\n{hands} hands in {elapsed:.2f}s ({rate:,.0f} hands/s), "
        f"blinds {cfg.small_blind}/{cfg.big_blind}, seed {cfg.seed}",
        f"{'Seat':<5}{'Bot':<16}{'Net chips':>12}{'bb/100':>10}{'Won':>7}{'Fixes':>7}{'Errors':>8}",
    ]
    ranked = sorted(enumerate(result.players), key=lambda sp: sp[1].net_chips, reverse=True)
    for seat, p in ranked:
        lines.append(
            f"{seat:<5}{p.name:<16}{p.net_chips:>+12,}"
            f"{p.bb_per_100(hands, cfg.big_blind):>+10.1f}{p.hands_won:>7}"
            f"{p.corrections:>7}{p.errors:>8}"
        )
    if not cfg.reset_stacks:
        lines.append(f"Final stacks: {result.final_stacks}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    bots = [
        create_bot(kind, f"{kind.title()}-{seat}", seed=args.seed * 1000 + seat)
        for seat, kind in enumerate(args.bot_kinds)
    ]
    listeners: list[EventListener] = []
    if args.verbose:
        formatter = HandLogFormatter(show_reasoning=not args.no_reasoning)

        def print_event(event: Event) -> None:
            line = formatter.format(event)
            if line is not None:
                print(line)

        listeners.append(print_event)

    config = MatchConfig(
        starting_stack=args.stack,
        small_blind=args.small_blind,
        big_blind=args.big_blind,
        seed=args.seed,
        reset_stacks=not args.freezeout,
    )
    started = time.perf_counter()
    result = Match(bots, config, listeners).run(args.hands)
    print(format_results(result, time.perf_counter() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())

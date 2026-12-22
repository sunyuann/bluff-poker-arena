"""Static views into Fox's brain for the CFR page.

* Two blueprint spots painted over every starting hand: the small blind's
  opening decision and the big blind facing a pot-sized raise.
* A river re-solve on a fixed board with full ranges, with exploitability
  measured along the way, so the page can plot CFR+ converging on a real
  Hold'em subgame.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from backend.bots.cfr_bot import RIVER_BUCKETS, RIVER_ITERATIONS, heat_row
from backend.cfr.abstraction import PREFLOP_BUCKETS
from backend.cfr.river_solver import RiverSpot, solve_river
from backend.cfr.trainer import StrategyStore
from backend.engine.cards import format_cards, parse_cards
from backend.engine.ranges import NUM_COMBOS

PREFLOP_SPOTS: tuple[tuple[str, str, str], ...] = (
    ("sb_open", "Small blind, first to act", "p0|preflop|b{b}||"),
    ("bb_vs_pot", "Big blind facing a pot-sized raise", "p1|preflop|b{b}||0:pot"),
)
DEMO_BOARD = "Ks 9h 7d 4c 2s"
DEMO_POT = 1_000
DEMO_STACK = 5_000
TRACE_AT: tuple[int, ...] = (1, 2, 3, 5, 8, 13, 20, 30, 50, 80, 130, 200, 300)


def blueprint_spots(store: StrategyStore[str]) -> list[dict[str, Any]]:
    """(fold, passive, aggressive) per preflop bucket for each showcase spot."""
    spots: list[dict[str, Any]] = []
    for key, title, pattern in PREFLOP_SPOTS:
        rows: list[tuple[float, float, float]] = []
        for b in range(PREFLOP_BUCKETS):
            node = store.nodes.get(pattern.format(b=b))
            if node is None:
                rows.append((0.0, 0.0, 0.0))
                continue
            labels = tuple(str(a) for a in node.actions)
            rows.append(heat_row(labels, node.average_strategy()))
        spots.append({"key": key, "title": title, "heat": rows})
    return spots


@lru_cache(maxsize=1)
def river_demo() -> dict[str, Any]:
    """Solve one river from scratch and record exploitability as it converges."""
    board = parse_cards(DEMO_BOARD)
    spot = RiverSpot(
        pot=DEMO_POT,
        hero_bet=0,
        villain_bet=0,
        hero_stack=DEMO_STACK,
        villain_stack=DEMO_STACK,
        big_blind=100,
    )
    full = [1.0] * NUM_COMBOS
    sol = solve_river(
        board,
        full,
        full,
        spot,
        buckets=RIVER_BUCKETS,
        iterations=RIVER_ITERATIONS,
        trace_at=TRACE_AT,
    )
    return {
        "board": format_cards(board),
        "pot": DEMO_POT,
        "stack": DEMO_STACK,
        "buckets": sol.buckets,
        "iterations": sol.iterations,
        "elapsed_ms": round(sol.elapsed_ms, 1),
        "exploit_pct": round(sol.exploit_pct, 4),
        "trace": [{"iteration": t, "exploit_pct": round(e, 4)} for t, e in sol.trace],
        "actions": [label for label, _ in sol.actions],
        "strategy": [[round(p, 4) for p in row] for row in sol.strategy],
    }


@lru_cache(maxsize=1)
def default_showcase() -> dict[str, Any]:
    """Showcase for the shipped Fox strategy (loaded and solved once per process)."""
    from backend.bots.cfr_bot import CFRBot
    from backend.bots.registry import create_bot

    bot = create_bot("professor", "Fox", seed=0)
    if not isinstance(bot, CFRBot):
        raise TypeError("professor is not a CFR bot")
    return showcase(bot.store)


def showcase(store: StrategyStore[str]) -> dict[str, Any]:
    return {
        "infosets": len(store.nodes),
        "iterations": store.iterations,
        "preflop_buckets": PREFLOP_BUCKETS,
        "spots": blueprint_spots(store),
        "river": river_demo(),
    }

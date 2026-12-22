"""Name -> bot factory lookup, used by the CLI and (later) the arena."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from backend.bots.base import Bot
from backend.bots.cast import make_kai, make_margaret, make_vince
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.bots.random_bot import RandomBot
from backend.bots.rule_bot import RuleBot

BotFactory = Callable[[str, int], Bot]  # (display name, seed) -> bot

_DEFAULT_STRATEGY = (
    Path(__file__).resolve().parent.parent / "cfr" / "strategies" / "professor.json.gz"
)


def _make_professor(name: str, seed: int, *, adaptive: bool = True) -> Bot:
    from backend.bots.cfr_bot import CFRBot
    from backend.cfr.holdem_abs import AbstractHoldEm, HoldEmConfig
    from backend.cfr.mccfr import ExternalSamplingMCCFR

    if _DEFAULT_STRATEGY.exists():
        return CFRBot(name, strategy_path=_DEFAULT_STRATEGY, seed=seed, adaptive=adaptive)
    # Tiny on-the-fly training so the CLI works before a full training run.
    store = ExternalSamplingMCCFR(
        AbstractHoldEm(HoldEmConfig(starting_stack=10), seed=seed), seed=seed
    ).train(200)
    return CFRBot(name, store=store, seed=seed, adaptive=adaptive)


BOT_TYPES: dict[str, BotFactory] = {
    "random": lambda name, seed: RandomBot(name, seed=seed),
    "rule": lambda name, _seed: RuleBot(name),
    "montecarlo": lambda name, seed: MonteCarloBot(name, seed=seed),
    "vince": lambda name, seed: make_vince(name, seed=seed),
    "margaret": lambda name, seed: make_margaret(name, seed=seed),
    "kai": lambda name, seed: make_kai(name, seed=seed),
    "professor": _make_professor,
}

# Variants for experiments (A/B tests). Not offered in the UI or the arena.
VARIANT_TYPES: dict[str, BotFactory] = {
    "professor_static": lambda name, seed: _make_professor(name, seed, adaptive=False),
}


def create_bot(kind: str, name: str, seed: int = 0) -> Bot:
    try:
        factory = BOT_TYPES[kind] if kind in BOT_TYPES else VARIANT_TYPES[kind]
    except KeyError:
        known = ", ".join(sorted(BOT_TYPES))
        raise ValueError(f"unknown bot type {kind!r} (known: {known})") from None
    return factory(name, seed)

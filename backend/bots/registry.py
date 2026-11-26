"""Name -> bot factory lookup, used by the CLI and (later) the arena."""

from __future__ import annotations

from collections.abc import Callable

from backend.bots.base import Bot
from backend.bots.random_bot import RandomBot
from backend.bots.rule_bot import RuleBot

BotFactory = Callable[[str, int], Bot]  # (display name, seed) -> bot

BOT_TYPES: dict[str, BotFactory] = {
    "random": lambda name, seed: RandomBot(name, seed=seed),
    "rule": lambda name, _seed: RuleBot(name),
}


def create_bot(kind: str, name: str, seed: int = 0) -> Bot:
    try:
        factory = BOT_TYPES[kind]
    except KeyError:
        known = ", ".join(sorted(BOT_TYPES))
        raise ValueError(f"unknown bot type {kind!r} (known: {known})") from None
    return factory(name, seed)

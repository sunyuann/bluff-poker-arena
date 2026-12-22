"""Bot interface and implementations.

Keep this package init light so ``backend.cfr.abstraction`` can import
``backend.bots.equity`` without circular imports through CFRBot.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from backend.bots.base import Bot, Decision

if TYPE_CHECKING:
    from backend.bots.cfr_bot import CFRBot
    from backend.bots.monte_carlo_bot import MonteCarloBot
    from backend.bots.personality import PersonalityBot, PersonalityParams
    from backend.bots.random_bot import RandomBot
    from backend.bots.rule_bot import RuleBot

__all__ = [
    "BOT_TYPES",
    "Bot",
    "CFRBot",
    "Decision",
    "MonteCarloBot",
    "PersonalityBot",
    "PersonalityParams",
    "RandomBot",
    "RuleBot",
    "create_bot",
    "make_kai",
    "make_margaret",
    "make_vince",
]


def __getattr__(name: str) -> Any:
    if name == "CFRBot":
        from backend.bots.cfr_bot import CFRBot

        return CFRBot
    if name == "MonteCarloBot":
        from backend.bots.monte_carlo_bot import MonteCarloBot

        return MonteCarloBot
    if name in ("PersonalityBot", "PersonalityParams"):
        from backend.bots import personality

        return getattr(personality, name)
    if name == "RandomBot":
        from backend.bots.random_bot import RandomBot

        return RandomBot
    if name == "RuleBot":
        from backend.bots.rule_bot import RuleBot

        return RuleBot
    if name in ("BOT_TYPES", "create_bot"):
        from backend.bots import registry

        return getattr(registry, name)
    if name in ("make_kai", "make_margaret", "make_vince"):
        from backend.bots import cast

        return getattr(cast, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

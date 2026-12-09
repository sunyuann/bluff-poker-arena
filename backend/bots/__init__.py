"""Bot interface and implementations."""

from backend.bots.base import Bot, Decision
from backend.bots.cast import make_kai, make_margaret, make_vince
from backend.bots.cfr_bot import CFRBot
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.bots.personality import PersonalityBot, PersonalityParams
from backend.bots.random_bot import RandomBot
from backend.bots.registry import BOT_TYPES, create_bot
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

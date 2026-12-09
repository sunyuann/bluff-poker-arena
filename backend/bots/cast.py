"""Named personality presets: Vince, Margaret, and Kai."""

from __future__ import annotations

from backend.bots.personality import PersonalityBot, PersonalityParams
from backend.bots.talk import KAI_TALK, MARGARET_TALK, VINCE_TALK

# Loose-aggressive, bluffs too much, holds grudges, loud lines.
VINCE = PersonalityParams(
    looseness=0.55,
    aggression=0.75,
    bluff_frequency=0.28,
    tilt_threshold_bb=25.0,
    tilt_hands=3,
    tilt_looseness_boost=0.15,
    tilt_aggression_boost=0.2,
    tilt_bluff_boost=0.2,
    grudge_threshold_bb=12.0,
    grudge_hands=8,
    grudge_aggression_boost=0.3,
    talk_chance=0.7,
    bet_fraction=0.75,
)

# Tight-passive retired maths teacher: dry, judgemental, rarely bluffs.
MARGARET = PersonalityParams(
    looseness=0.15,
    aggression=0.25,
    bluff_frequency=0.03,
    tilt_threshold_bb=40.0,
    tilt_hands=2,
    tilt_looseness_boost=0.1,
    tilt_aggression_boost=0.1,
    tilt_bluff_boost=0.05,
    grudge_threshold_bb=25.0,
    grudge_hands=4,
    grudge_aggression_boost=0.15,
    talk_chance=0.35,
    bet_fraction=0.55,
)

# Tilts hard after losses, crypto-bro slang, loose when steaming.
KAI = PersonalityParams(
    looseness=0.4,
    aggression=0.55,
    bluff_frequency=0.18,
    tilt_threshold_bb=12.0,
    tilt_hands=6,
    tilt_looseness_boost=0.35,
    tilt_aggression_boost=0.4,
    tilt_bluff_boost=0.35,
    grudge_threshold_bb=15.0,
    grudge_hands=5,
    grudge_aggression_boost=0.2,
    talk_chance=0.65,
    bet_fraction=0.7,
)


def make_vince(name: str = "Vince", seed: int | None = None) -> PersonalityBot:
    return PersonalityBot(name, VINCE, VINCE_TALK, seed=seed)


def make_margaret(name: str = "Margaret", seed: int | None = None) -> PersonalityBot:
    return PersonalityBot(name, MARGARET, MARGARET_TALK, seed=seed)


def make_kai(name: str = "Kai", seed: int | None = None) -> PersonalityBot:
    return PersonalityBot(name, KAI, KAI_TALK, seed=seed)

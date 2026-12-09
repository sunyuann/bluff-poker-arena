"""Pre-written table-talk pools with cooldowns so chat stays sparse."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

# Event keys used by PersonalityBot when asking for a line.
BIG_WIN = "big_win"
BAD_BEAT = "bad_beat"
BLUFF_CAUGHT = "bluff_caught"
FOLD = "fold"
TILT = "tilt"
RAISE = "raise"
GRUDGE = "grudge"


@dataclass(frozen=True, slots=True)
class TalkPool:
    """A named character's lines, keyed by event type."""

    lines: dict[str, tuple[str, ...]]

    def get(self, event: str) -> tuple[str, ...]:
        return self.lines.get(event, ())


@dataclass(slots=True)
class Talker:
    """Picks a line from a pool, respecting a global cooldown between chats."""

    pool: TalkPool
    cooldown_hands: int = 3
    seed: int | None = None
    _rng: random.Random = field(init=False)
    _hands_until_ready: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def tick_hand(self) -> None:
        if self._hands_until_ready > 0:
            self._hands_until_ready -= 1

    def maybe_say(self, event: str, *, chance: float = 1.0) -> str | None:
        if self._hands_until_ready > 0 or chance <= 0:
            return None
        lines = self.pool.get(event)
        if not lines or self._rng.random() > chance:
            return None
        self._hands_until_ready = self.cooldown_hands
        return self._rng.choice(lines)


VINCE_TALK = TalkPool(
    {
        RAISE: (
            "Let's dance.",
            "You think you're folding this?",
            "Pressure. Always pressure.",
            "Don't make me put you all in.",
        ),
        FOLD: (
            "Fine. Take it.",
            "I'll get you next one.",
            "Whatever.",
        ),
        BIG_WIN: (
            "Told you. Don't mess with me.",
            "That's how you stack off.",
            "Easy money.",
        ),
        BAD_BEAT: (
            "You rivered me? Unbelievable.",
            "That was my pot.",
            "I had you crushed!",
        ),
        BLUFF_CAUGHT: (
            "Alright, you got me.",
            "Nice call. Won't happen again.",
        ),
        TILT: (
            "I'm coming for every chip.",
            "Nobody leaves until I get even.",
            "This table owes me.",
        ),
        GRUDGE: (
            "Still thinking about that pot you took.",
            "You and me. Again.",
            "Payback time.",
        ),
    }
)

MARGARET_TALK = TalkPool(
    {
        RAISE: (
            "A calculated raise.",
            "The maths favours this.",
            "I believe this is correct.",
        ),
        FOLD: (
            "Discretion is the better part of valour.",
            "Not today.",
            "I'll pass.",
        ),
        BIG_WIN: (
            "As expected.",
            "Elementary.",
            "One should always do the arithmetic.",
        ),
        BAD_BEAT: (
            "Statistically improbable. Annoying.",
            "Variance. How tiresome.",
            "That was... suboptimal for me.",
        ),
        BLUFF_CAUGHT: (
            "A failed experiment.",
            "Hmm. Noted.",
        ),
        TILT: (
            "I am becoming... less patient.",
            "This is irregular.",
        ),
        GRUDGE: (
            "I remember that pot.",
            "You were fortunate. I am not.",
        ),
    }
)

KAI_TALK = TalkPool(
    {
        RAISE: (
            "Sending it. WAGMI.",
            "Full send.",
            "This print is gonna be huge.",
            "Ape the pot.",
        ),
        FOLD: (
            "Ngmi on this one.",
            "Cutting losses. Rekt avoided.",
            "Not my bag.",
        ),
        BIG_WIN: (
            "We're so back.",
            "Up only.",
            "Printed. Absolute cinema.",
            "LFG!",
        ),
        BAD_BEAT: (
            "Bro that was a rug.",
            "I got absolutely rekt.",
            "This chain is broken.",
            "Down bad. Actually down bad.",
        ),
        BLUFF_CAUGHT: (
            "Caught mid-rug. Respect.",
            "You read the chart. Fair.",
        ),
        TILT: (
            "I'm tilted fr. Full degen mode.",
            "NGMI? Watch this.",
            "Revenge arc loading...",
            "All in vibes. No stop loss.",
        ),
        GRUDGE: (
            "You rugged me last pot. Not forgetting.",
            "Debt collector season.",
        ),
    }
)

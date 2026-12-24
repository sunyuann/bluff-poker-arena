"""Table-talk director: in-character banter that makes a live table feel like a film.

Every bot gets a voice from the animal cast (Bull snorts and charges, Owl hoots
and judges, Cat purrs then hisses...). The director decides, from **public
information only**, who says what:

* the actor speaks just before their move ("Oh, this hand sucks!" then a fold);
* another seat may react to a big move, and the actor may fire back;
* the winner gloats and the biggest loser grumbles at them when a hand ends.

Lines never depend on hole cards or equity, so table talk can't leak a hand to
the human in Sit & Play. ``chatter`` (0..1) scales how often anyone speaks; the
live UI turns it up for the slow "Movie" pace and down for fast play.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from backend.arena import narrator
from backend.engine.actions import ActionType
from backend.engine.cards import Card
from backend.engine.events import Narration, PotAwarded, TableTalk
from backend.engine.observation import Street

# Situations ----------------------------------------------------------------
FOLD = "fold"
FOLD_VS = "fold_vs"  # folding to {to}'s bet
CHECK = "check"
CALL = "call"
CALL_VS = "call_vs"  # calling {to}'s bet
BET = "bet"
RAISE_VS = "raise_vs"  # re-raising {to}
ALL_IN = "allin"
REACT_AGGR = "react_aggr"  # someone else bet or raised
REACT_ALL_IN = "react_allin"
REACT_FOLD = "react_fold"  # someone else folded to a bet
RETORT = "retort"  # answering whoever just needled you
WIN = "win"
LOSE = "lose"  # lost a big pot to {to}
STREET = "street"  # a new board card lands
RIVAL = "rival"  # facing {to}, who has beaten you in big pots before
REVENGE = "revenge"  # finally beat {to}, who had beaten you

_DEFAULT_MOODS: dict[str, str] = {
    FOLD: "sad",
    FOLD_VS: "sad",
    CHECK: "calm",
    CALL: "thinking",
    CALL_VS: "thinking",
    BET: "smug",
    RAISE_VS: "smug",
    ALL_IN: "smug",
    REACT_AGGR: "thinking",
    REACT_ALL_IN: "thinking",
    REACT_FOLD: "smug",
    RETORT: "smug",
    WIN: "happy",
    LOSE: "sad",
    STREET: "thinking",
    RIVAL: "smug",
    REVENGE: "happy",
}


@dataclass(frozen=True, slots=True)
class Voice:
    """One character's lines per situation. ``{to}`` is replaced by a seat name."""

    lines: dict[str, tuple[str, ...]]
    moods: dict[str, str] = field(default_factory=dict)
    # How chatty this character is relative to the table (Eagle is terse).
    talkative: float = 1.0

    def mood(self, situation: str) -> str:
        return self.moods.get(situation, _DEFAULT_MOODS.get(situation, "calm"))


BULL = Voice(
    talkative=1.25,
    moods={
        FOLD: "mad",
        FOLD_VS: "mad",
        LOSE: "mad",
        RETORT: "mad",
        REACT_AGGR: "mad",
        RIVAL: "mad",
    },
    lines={
        FOLD: (
            "Oh, this hand sucks!",
            "*snorts* Garbage. I'm out.",
            "Who shuffled this mess?!",
            "Ugh. Moo-ving on.",
        ),
        FOLD_VS: (
            "Fine, {to}. Enjoy your little pot.",
            "*paws the felt* Next time, {to}. Next time.",
            "You got lucky, {to}. I'm seeing red.",
            "Take it, {to}. I'm remembering this.",
        ),
        CHECK: (
            "*snorts* Go on then. Check.",
            "Saving my charge for later.",
            "Check. Don't get comfy.",
        ),
        CALL: ("I'll keep you company.", "*stamps hoof* Call.", "Not leaving. Ever."),
        CALL_VS: (
            "I don't believe you, {to}.",
            "Show me what you've got, {to}.",
            "You're bluffing, {to}. I can smell it.",
        ),
        BET: (
            "Pressure. Always pressure.",
            "Horns down. Here I come!",
            "*snorts* Pay up or get out.",
        ),
        RAISE_VS: (
            "Back at you, {to}!",
            "You call that a bet, {to}? THIS is a bet.",
            "*lowers horns* Charge!",
        ),
        ALL_IN: (
            "ALL OF IT! *stampede*",
            "Everything in. Try me.",
            "I'm sending the whole herd!",
        ),
        REACT_AGGR: (
            "Cute bet, {to}. Real cute.",
            "*nostrils flare* Watch it, {to}.",
            "Ooh, {to} grew horns.",
        ),
        REACT_ALL_IN: ("Big moo-ve, {to}.", "*snorts* Somebody's brave."),
        REACT_FOLD: ("Run home, {to}!", "Ha! {to} blinked.", "That's right, {to}. Scatter."),
        RETORT: (
            "Keep talking, {to}. I'll take your chips too.",
            "Say that again, {to}. I dare you.",
            "*steam from nostrils* Watch it, {to}.",
        ),
        WIN: (
            "Told you. Don't mess with me!",
            "*victory stomp* Who's the boss? Me!",
            "Easy money. Moo-ve over.",
        ),
        LOSE: (
            "That was MY pot, {to}!",
            "*kicks dirt* Unbelievable, {to}.",
            "You'll pay for that, {to}.",
        ),
        STREET: (
            "*paws the ground* Come on, give me something!",
            "Ugh. Ugly card.",
            "Now we're talking!",
        ),
        RIVAL: ("You again, {to}. I haven't forgotten.", "*snorts* {to}. This time it's personal."),
        REVENGE: ("Payback, {to}! How's that feel?", "*victory stomp* Told you I'd get you, {to}!"),
    },
)

OWL = Voice(
    talkative=0.75,
    moods={REACT_AGGR: "smug", REACT_ALL_IN: "smug", LOSE: "sad"},
    lines={
        FOLD: (
            "Discretion is the better part of valour.",
            "Hoo. Not this one.",
            "*tucks head under wing* Pass.",
        ),
        FOLD_VS: ("Take it, {to}. I can wait.", "Hoo-ever you like, {to}. Fold."),
        CHECK: ("Hoo. Check.", "I'll simply observe.", "*blinks slowly* Check."),
        CALL: ("I'll see one more card.", "*swivels head* Call."),
        CALL_VS: ("I've seen this before, {to}. Call.", "Hmm. I don't trust you, {to}."),
        BET: ("A calculated bet.", "The arithmetic favours me.", "*ruffles feathers* Bet."),
        RAISE_VS: ("Hoo, {to}. Wrong tree.", "I'm afraid I must raise, {to}."),
        ALL_IN: ("Everything. I've waited all night for this.", "Hoo-hoo. All in."),
        REACT_AGGR: (
            "Predictable, {to}.",
            "*one eye opens* Again, {to}?",
            "How very loud of you, {to}.",
        ),
        REACT_ALL_IN: ("Bold, {to}. Rarely wise.", "Hoo. Somebody's desperate."),
        REACT_FOLD: ("Sensible, {to}.", "Wise. For once, {to}."),
        RETORT: (
            "I've been awake longer than you, {to}.",
            "Hoo cares, {to}?",
            "Do keep squawking, {to}.",
        ),
        WIN: ("As expected.", "Elementary, really.", "*satisfied hoot* Patience pays."),
        LOSE: (
            "Statistically improbable, {to}. Annoying.",
            "*feathers bristle* Variance.",
            "Enjoy it, {to}. It won't last.",
        ),
        STREET: (
            "Hmm. Interesting texture.",
            "*head swivels all the way round* I saw that.",
        ),
        RIVAL: ("Ah, {to}. We meet again.", "I've been watching you, {to}. Closely."),
        REVENGE: ("Balance restored, {to}.", "Hoo's laughing now, {to}?"),
    },
)

CAT = Voice(
    talkative=1.2,
    moods={LOSE: "mad", RETORT: "mad", FOLD_VS: "mad", RIVAL: "mad"},
    lines={
        FOLD: (
            "Ngmi on this one. *licks paw*",
            "Meh. Not my bag.",
            "*knocks a chip off the table* Oops. Fold.",
        ),
        FOLD_VS: ("Rugged by {to} again. Cool cool cool.", "*flattens ears* Fine, {to}."),
        CHECK: ("*purrs* Check.", "Vibe check. Passed.", "*yawns* Wake me when it's my pot."),
        CALL: ("Aping in. Call.", "Meow-ney on the line!"),
        CALL_VS: ("You're bluffing, {to}. My whiskers know.", "Not falling for it, {to}."),
        BET: ("Full send!", "This print is gonna be huge.", "*tail swish* Bet."),
        RAISE_VS: ("Raise you back, {to}. WAGMI.", "Pounce! Raise, {to}."),
        ALL_IN: (
            "ALL IN. No stop loss. *zoomies*",
            "Sending the whole bag!",
            "Nine lives, one stack. All in!",
        ),
        REACT_AGGR: ("Big talk, {to}. *hiss*", "Ooh, {to}'s pumping."),
        REACT_ALL_IN: ("Degen move, {to}. Respect.", "*puffs tail* Whoa."),
        REACT_FOLD: ("Paper paws, {to}!", "Ngmi, {to}."),
        RETORT: ("Hiss! Mind your business, {to}.", "Who asked, {to}? *licks paw*"),
        WIN: ("We're so back!", "Up only. *purrs*", "Printed. Absolute cinema."),
        LOSE: ("Bro, {to} just rugged me.", "*HISSS* Down bad.", "I'm tilted fr, {to}."),
        STREET: ("*pupils go huge* Ooh, that card!", "Pump it, dealer!"),
        RIVAL: ("You rugged me before, {to}. Not again.", "*arches back* {to}. Round two."),
        REVENGE: ("Revenge arc complete, {to}. LFG!", "Who's down bad now, {to}? *purrs*"),
    },
)

FOX = Voice(
    talkative=0.7,
    lines={
        FOLD: ("Frequencies say fold.", "Fold. As planned.", "*tail flick* Not in my range."),
        FOLD_VS: ("Well played, {to}. Statistically.", "Fold. Noted, {to}."),
        CHECK: ("Check. Balanced.", "Check, at equilibrium.", "*tail flick* Your move."),
        CALL: ("Call. Mixed, of course.", "The strategy says continue."),
        CALL_VS: ("Your range is wider than you think, {to}.", "I've tracked you, {to}. Call."),
        BET: ("Bet. Balanced.", "As the average strategy suggests."),
        RAISE_VS: ("Exploitable, {to}. Raise.", "Your frequencies betray you, {to}."),
        ALL_IN: ("All in. Solved.", "The river solve agrees. All in."),
        REACT_AGGR: ("Over-aggressive, {to}. Logged.", "*ears perk* Interesting line, {to}."),
        REACT_ALL_IN: ("High variance, {to}.", "*narrows eyes* Noted, {to}."),
        REACT_FOLD: ("Over-folding, {to}. Logged.", "Thank you for the data, {to}."),
        RETORT: ("I've already solved you, {to}.", "Noise, {to}. Just noise."),
        WIN: ("Equilibrium wins.", "*smug grin* Solved.", "Frequencies checked."),
        LOSE: ("Variance, {to}. Merely variance.", "Regret updated."),
        STREET: ("Recomputing…", "*tail flicks* Ranges just shifted."),
        RIVAL: ("I have a file on you, {to}.", "Our history says you're bluffing, {to}."),
        REVENGE: ("Exploited, {to}. As modelled.", "Regret minimised, {to}."),
    },
)

BEAVER = Voice(
    talkative=0.85,
    lines={
        FOLD: ("Sims say fold.", "Not worth the wood.", "*gnaws a chip* Fold."),
        FOLD_VS: ("Price is too high, {to}.", "Dam it. Your pot, {to}."),
        CHECK: ("Check. Building slowly.", "*taps tail* Check."),
        CALL: ("Pot odds say call.", "Equity clears the price."),
        CALL_VS: (
            "Ran 1,500 sims on you, {to}. Call.",
            "The numbers like you less than you do, {to}.",
        ),
        BET: ("Value bet. Dam good one.", "Busy beaver. Bet."),
        RAISE_VS: ("Ran the sims, {to}. Raise.", "Building a dam on you, {to}. Raise."),
        ALL_IN: ("The maths says all in. So: all in.", "The whole dam stack."),
        REACT_AGGR: ("That's a dam big bet, {to}.", "Hm, {to}. Building something?"),
        REACT_ALL_IN: ("Risky dam, {to}.", "*stops chewing* Whoa, {to}."),
        REACT_FOLD: ("Correct fold, {to}. Probably.", "Good discipline, {to}."),
        RETORT: ("I build, {to}. You splash.", "Numbers don't lie, {to}."),
        WIN: ("Slow and steady.", "Another log on the pile.", "*happy tail slap* Dam right!"),
        LOSE: ("The sims didn't see that coming, {to}.", "Dam it all."),
        STREET: ("Recounting outs…", "*chews thoughtfully* Hm. Changes the maths."),
        RIVAL: ("You flooded my dam last time, {to}.", "Rebuilt and ready, {to}."),
        REVENGE: ("Dam repaired, {to}. With your chips.", "All square, {to}. Numbers win."),
    },
)

EAGLE = Voice(
    talkative=0.5,
    lines={
        FOLD: ("Fold. Next.", "By the book.", "*preens* Fold."),
        FOLD_VS: ("Fold. Your pot, {to}.",),
        CHECK: ("Check.",),
        CALL: ("Call.", "Chart says call."),
        CALL_VS: ("Call, {to}.",),
        BET: ("Raise for value.", "Bet."),
        RAISE_VS: ("Raise, {to}. Textbook.",),
        ALL_IN: ("All in. *screech*",),
        REACT_AGGR: ("Loose, {to}.", "*sharp stare* Careful, {to}."),
        REACT_ALL_IN: ("Reckless, {to}.",),
        REACT_FOLD: ("Correct, {to}.",),
        RETORT: ("Noted, {to}.", "*unblinking stare* Done, {to}?"),
        WIN: ("*victory screech* Textbook.", "Discipline pays."),
        LOSE: ("Variance. Moving on.",),
        STREET: ("*scans the board* Noted.",),
        RIVAL: ("Again, {to}.", "I remember you, {to}."),
        REVENGE: ("Corrected, {to}.",),
    },
)

RACCOON = Voice(
    talkative=1.1,
    moods={FOLD: "happy", LOSE: "calm"},
    lines={
        FOLD: ("Eh, why not. Fold!", "*drops cards in the bin* Snack time.", "Boring hand. Bye!"),
        FOLD_VS: ("You scare me, {to}! Kidding. Fold.", "Bye, {to}! *rummages*"),
        CHECK: ("Check? Check.", "Ooh, shiny. Oh, my turn? Check."),
        CALL: ("Sure! Call!", "*rummaging noises* Call."),
        CALL_VS: ("Whatever {to} is selling, I'm buying.", "Call, {to}! For fun!"),
        BET: ("Surprise!", "*throws chips like confetti* Wheee!"),
        RAISE_VS: ("Raise, {to}! No idea why!", "Chaos, {to}. Embrace it."),
        ALL_IN: ("ALL IN! *cackles*", "Legal is enough. All of it!"),
        REACT_AGGR: ("Ooh, {to} is fancy.", "*eyes {to}'s chips* Shiny…"),
        REACT_ALL_IN: ("Wheee! Do it, {to}!", "Ooh, {to} went for it!"),
        REACT_FOLD: ("Bye-bye, {to}!", "More snacks for us, {to}!"),
        RETORT: ("Can't hear you, {to}. I'm in the bin.", "Nice hat, {to}."),
        WIN: ("Wait, I won? *trash-can dance*", "Treasure!"),
        LOSE: ("Easy come, easy go, {to}.", "*rummages for more chips* Got any spare, {to}?"),
        STREET: ("Ooh, shiny cards!", "*sniffs the board* Smells like a win."),
        RIVAL: ("Oh, it's you, {to}! My favourite victim!", "Rematch, {to}! I brought snacks."),
        REVENGE: ("Got my chips back, {to}! And some of yours!",),
    },
)

GENERIC = Voice(
    talkative=0.4,
    lines={
        FOLD: ("Fold.",),
        CALL_VS: ("Call, {to}.",),
        BET: ("Bet.",),
        ALL_IN: ("All in.",),
        WIN: ("Ship it.",),
        LOSE: ("Nice hand, {to}.",),
        RIVAL: ("Again, {to}.",),
        REVENGE: ("Got you back, {to}.",),
    },
)

_VOICES: dict[str, Voice] = {
    "bull": BULL,
    "vince": BULL,
    "owl": OWL,
    "margaret": OWL,
    "cat": CAT,
    "kai": CAT,
    "fox": FOX,
    "professor": FOX,
    "beaver": BEAVER,
    "montecarlo": BEAVER,
    "monte": BEAVER,
    "eagle": EAGLE,
    "rule": EAGLE,
    "raccoon": RACCOON,
    "random": RACCOON,
}

# How likely the actor is to speak for each situation at full chatter.
_ACTOR_CHANCE: dict[str, float] = {
    FOLD: 0.45,
    FOLD_VS: 0.85,
    CHECK: 0.3,
    CALL: 0.4,
    CALL_VS: 0.8,
    BET: 0.85,
    RAISE_VS: 0.95,
    ALL_IN: 1.0,
}

# Let the scene breathe: right after someone speaks, the next line is less
# likely (index = beats since the last line). Big moments ignore this.
_BREATHE = (0.1, 0.35, 0.65, 1.0)


def _base_key(name: str) -> str:
    match = re.match(r"[a-z]+", name.strip().lower())
    return match.group(0) if match else ""


def voice_for(name: str) -> Voice:
    """Voice for a seat name such as ``Bull-0`` or ``professor_static``."""
    return _VOICES.get(_base_key(name), GENERIC)


def _label(name: str) -> str:
    base = re.split(r"[-_ ]|\d", name.strip(), maxsplit=1)[0]
    return base[:1].upper() + base[1:] if base else name


@dataclass(slots=True)
class Director:
    """Picks who speaks and what they say. Owns its own RNG (never the deck's)."""

    names: Sequence[str]
    humans: Collection[int] = ()
    seed: int = 0
    chatter: float = 0.0
    _rng: random.Random = field(init=False)
    _labels: list[str] = field(init=False)
    _voices: list[Voice] = field(init=False)
    _last_text: dict[int, str] = field(init=False, default_factory=dict)
    _quiet: int = field(init=False, default=len(_BREATHE))
    # (winner, loser) -> big pots the winner has taken off the loser.
    _beaten: Counter[tuple[int, int]] = field(init=False, default_factory=Counter)
    _feuds_called: set[frozenset[int]] = field(init=False, default_factory=set)
    _queued: list[Narration] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed * 7919 + 17)
        self._voices = [voice_for(n) for n in self.names]
        self._labels = self._seat_labels()

    def _seat_labels(self) -> list[str]:
        """Same names the UI shows: "Owl", or "Bull 1"/"Bull 2" when a mascot repeats."""
        base = ["human" if i in self.humans else _label(n) for i, n in enumerate(self.names)]
        out: list[str] = []
        for seat, label in enumerate(base):
            same = [i for i, other in enumerate(base) if other == label]
            if len(same) > 1 and label != "human":
                out.append(f"{label} {same.index(seat) + 1}")
            else:
                out.append(label)
        return out

    def label(self, seat: int) -> str:
        return self._labels[seat]

    def grudge(self, seat: int, against: int) -> int:
        """How many big pots ``against`` has taken off ``seat``."""
        return self._beaten[(against, seat)]

    def take_narration(self) -> list[Narration]:
        out, self._queued = self._queued, []
        return out

    def _narrate(self, chance: float) -> bool:
        if self.chatter <= 0 or self._rng.random() >= chance * self.chatter:
            return False
        self._quiet = 0  # the animals give the narrator room
        return True

    # -- picking ---------------------------------------------------------
    def _roll(self, seat: int, chance: float, *, breathe: float = 0.0) -> bool:
        """``breathe`` is the floor on the cool-down after a line (1.0 = ignore it)."""
        if seat in self.humans or self.chatter <= 0:
            return False
        p = min(1.0, chance * self.chatter * self._voices[seat].talkative)
        p *= max(breathe, _BREATHE[min(self._quiet, len(_BREATHE) - 1)])
        return self._rng.random() < p

    def _line(self, seat: int, situation: str, to: int | None) -> TableTalk | None:
        voice = self._voices[seat]
        pool = voice.lines.get(situation, ())
        if to is not None:
            options = [t for t in pool if "{to}" in t] or [t for t in pool if "{to}" not in t]
        else:
            options = [t for t in pool if "{to}" not in t]
        fresh = [t for t in options if t != self._last_text.get(seat)]
        if not fresh:
            return None
        template = self._rng.choice(fresh)
        self._last_text[seat] = template
        self._quiet = 0
        target = to if "{to}" in template else None
        text = template.replace("{to}", self.label(target)) if target is not None else template
        return TableTalk(seat=seat, text=text, to=target, mood=voice.mood(situation))

    # -- moments ---------------------------------------------------------
    def before_action(
        self,
        seat: int,
        action: ActionType,
        *,
        all_in: bool,
        aggressor: int | None,
    ) -> TableTalk | None:
        """What the actor says just before their move lands."""
        self._quiet += 1
        target = aggressor if aggressor is not None and aggressor != seat else None
        if all_in and action in (ActionType.BET, ActionType.RAISE):
            situation = ALL_IN
        elif action is ActionType.FOLD:
            situation = FOLD_VS if target is not None else FOLD
        elif action is ActionType.CHECK:
            situation = CHECK
        elif action is ActionType.CALL:
            situation = CALL_VS if target is not None else CALL
        elif action is ActionType.RAISE and target is not None:
            situation = RAISE_VS
        else:
            situation = BET
        chance = _ACTOR_CHANCE[situation]
        feud = target is not None and self.grudge(seat, target) >= 2
        if feud and situation != CHECK and self._rng.random() < 0.3:
            situation = RIVAL
        if not self._roll(seat, chance, breathe=0.6 if situation in (ALL_IN, RIVAL) else 0):
            return None
        line = self._line(seat, situation, target)
        if line is not None and situation == RIVAL and target is not None:
            pair = frozenset((seat, target))
            if pair not in self._feuds_called and self._narrate(0.8):
                self._feuds_called.add(pair)
                times = self._beaten[(seat, target)] + self._beaten[(target, seat)]
                text = narrator.feud_line(self.label(seat), self.label(target), times, self._rng)
                self._queued.append(Narration(text, cue="feud"))
        return line

    def reactions(
        self,
        actor: int,
        action: ActionType,
        *,
        all_in: bool,
        facing_bet: bool,
        live: Sequence[int],
    ) -> list[TableTalk]:
        """Someone else needles the actor; sometimes the actor fires back."""
        if all_in and action in (ActionType.BET, ActionType.RAISE):
            situation, chance = REACT_ALL_IN, 0.7
        elif action in (ActionType.BET, ActionType.RAISE):
            situation, chance = REACT_AGGR, 0.45
        elif action is ActionType.FOLD and facing_bet:
            situation, chance = REACT_FOLD, 0.25
        else:
            return []
        others = [s for s in live if s != actor and s not in self.humans]
        if not others:
            return []
        reactor = self._rng.choice(others)
        if not self._roll(reactor, chance, breathe=0.45 if situation == REACT_ALL_IN else 0):
            return []
        jab = self._line(reactor, situation, actor)
        if jab is None:
            return []
        out = [jab]
        if actor not in self.humans and self._roll(actor, 0.4, breathe=1.0):
            retort = self._line(actor, RETORT, reactor)
            if retort is not None:
                out.append(retort)
        return out

    def on_street(self, live: Sequence[int]) -> TableTalk | None:
        speakers = [s for s in live if s not in self.humans]
        if not speakers:
            return None
        seat = self._rng.choice(speakers)
        self._quiet += 1
        return self._line(seat, STREET, None) if self._roll(seat, 0.35) else None

    def hand_over(self, net: Sequence[int], big_blind: int) -> list[TableTalk]:
        """Winner gloats (or savours revenge); the biggest loser grumbles at them."""
        if not net or max(net) <= 0:
            return []
        winner = max(range(len(net)), key=lambda s: net[s])
        loser = min(range(len(net)), key=lambda s: net[s])
        out: list[TableTalk] = []
        big_pot = max(net) >= 15 * big_blind
        hurt = net[loser] <= -15 * big_blind and loser != winner
        revenge = hurt and self.grudge(winner, loser) >= 2
        if revenge and self._roll(winner, 1.0, breathe=1.0):
            line = self._line(winner, REVENGE, loser)
            if line is not None:
                out.append(line)
        elif self._roll(winner, 0.9 if big_pot else 0.3, breathe=1.0):
            target = loser if net[loser] < 0 and self._rng.random() < 0.35 else None
            line = self._line(winner, WIN, target)
            if line is not None:
                out.append(line)
        if revenge:
            self._beaten[(loser, winner)] -= 1  # one old score settled
        elif hurt:
            self._beaten[(winner, loser)] += 1
        if (
            net[loser] <= -15 * big_blind
            and loser != winner
            and self._roll(loser, 0.55, breathe=1.0)
        ):
            line = self._line(loser, LOSE, winner)
            if line is not None:
                out.append(line)
        return out

    # -- narrator --------------------------------------------------------
    def narrate_street(self, street: Street, board: Sequence[Card], pot: int) -> Narration | None:
        if street is Street.FLOP and len(board) == 3:
            text = narrator.read_flop(board, self._rng)
            chance = 0.7
        elif street in (Street.TURN, Street.RIVER) and len(board) >= 4:
            text = narrator.read_card(street, board, pot, self._rng)
            chance = 0.35 if street is Street.TURN else 0.55
        else:
            return None
        return Narration(text, cue="street") if self._narrate(chance) else None

    def narrate_all_in(self, seat: int, amount: int) -> Narration | None:
        if not self._narrate(0.9):
            return None
        return Narration(narrator.all_in_line(self.label(seat), amount, self._rng), cue="allin")

    def narrate_pot(
        self, pot: PotAwarded, shown: bool, net: Sequence[int], big_blind: int
    ) -> Narration | None:
        """Call the main pot. Must run before :meth:`hand_over` updates the feud book."""
        if pot.pot_index != 0 or not pot.winners:
            return None
        winner = pot.winners[0]
        loser = min(range(len(net)), key=lambda s: net[s]) if net else winner
        if (
            loser != winner
            and net[loser] <= -15 * big_blind
            and self.grudge(winner, loser) >= 2
            and self._narrate(1.0)
        ):
            text = narrator.revenge_line(self.label(winner), self.label(loser), self._rng)
            return Narration(text, cue="revenge")
        if shown and self._narrate(1.0):
            text = narrator.showdown_line(
                self.label(winner), pot.amount, pot.description, self._rng
            )
            return Narration(text, cue="showdown")
        if not shown and pot.amount >= 15 * big_blind and self._narrate(0.5):
            text = narrator.uncontested_line(self.label(winner), pot.amount, self._rng)
            return Narration(text, cue="showdown")
        return None

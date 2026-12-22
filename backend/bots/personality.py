"""Configurable personality bots built on the Monte Carlo equity core.

Each personality is a parameter set:

* ``looseness`` — how far below pot odds equity can fall and still call
* ``aggression`` — how low equity can be and still raise for "value"
* ``bluff_frequency`` — chance to raise with a weak hand when raising is legal
* ``tilt`` — after a big loss, temporary looseness/aggression/bluff boosts
* ``grudges`` — extra aggression against a seat that recently won a big pot from us

Table talk is separate: lines are picked from a pool with a cooldown so chat
is not spammy. Reasoning always explains the equity maths; table talk is the
character flavour on top.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from backend.bots.base import Bot, Decision, Insight
from backend.bots.equity import estimate_equity
from backend.bots.talk import (
    BAD_BEAT,
    BIG_WIN,
    BLUFF_CAUGHT,
    FOLD,
    GRUDGE,
    RAISE,
    TILT,
    Talker,
    TalkPool,
)
from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.events import (
    Event,
    HandEnded,
    HandStarted,
    PlayerActed,
    PotAwarded,
    ShowdownRevealed,
    TiltStarted,
)
from backend.engine.observation import PlayerObservation


@dataclass(frozen=True, slots=True)
class PersonalityParams:
    """Knobs that turn the equity core into a character. All floats in ``[0, 1]``
    unless noted, where 0 is tight/passive/quiet and 1 is the extreme."""

    looseness: float = 0.3
    aggression: float = 0.4
    bluff_frequency: float = 0.1
    # Big-blind multiples: a loss of this size (or more) triggers tilt / a grudge.
    tilt_threshold_bb: float = 20.0
    tilt_hands: int = 4  # how long tilt lasts
    tilt_looseness_boost: float = 0.25
    tilt_aggression_boost: float = 0.3
    tilt_bluff_boost: float = 0.25
    grudge_threshold_bb: float = 15.0
    grudge_hands: int = 6
    grudge_aggression_boost: float = 0.25
    talk_chance: float = 0.55  # chance to speak when an event fires and cooldown allows
    bet_fraction: float = 0.66
    iterations: int = 1_500  # slightly fewer than MonteCarloBot; personalities chat more

    def __post_init__(self) -> None:
        for name in (
            "looseness",
            "aggression",
            "bluff_frequency",
            "tilt_looseness_boost",
            "tilt_aggression_boost",
            "tilt_bluff_boost",
            "grudge_aggression_boost",
            "talk_chance",
        ):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be in [0, 1], got {value}")


class PersonalityBot(Bot):
    """Equity-based bot with tilt, grudges, and scripted table talk."""

    def __init__(
        self,
        name: str,
        params: PersonalityParams,
        talk: TalkPool,
        *,
        seed: int | None = None,
    ) -> None:
        super().__init__(name)
        self.params = params
        self.seed = seed
        self._rng = random.Random(seed)
        self._talker = Talker(talk, cooldown_hands=3, seed=None if seed is None else seed + 99)
        self._big_blind = 100
        self._tilt_remaining = 0
        self._grudge_seat: int | None = None
        self._grudge_remaining = 0
        self._decision_count = 0
        # Hand-scoped bookkeeping for talk triggers.
        self._showed_down = False
        self._folded = False
        self._last_action: ActionType | None = None
        self._pending_talk: str | None = None  # spoken on the next decide()
        self._pending_events: list[Event] = []

    def drain_events(self) -> list[Event]:
        events = self._pending_events
        self._pending_events = []
        return events

    # ------------------------------------------------------------------ decide

    def decide(self, observation: PlayerObservation) -> Decision:
        if self.seat is None:
            self.bind_seat(observation.seat)
        opponents = max(1, len(observation.opponents_in_hand))
        seed = None if self.seed is None else self.seed + self._decision_count
        self._decision_count += 1
        estimate = estimate_equity(
            observation.hole_cards,
            observation.board,
            opponents=opponents,
            iterations=self.params.iterations,
            seed=seed,
        )
        decision = self._decide(observation, estimate.equity)
        talk = self._pending_talk
        self._pending_talk = None
        if talk is None:
            talk = self._talk_for_action(decision.action)
        return Decision(
            decision.action,
            decision.amount,
            decision.reasoning,
            talk,
            insight=decision.insight,
        )

    def _decide(self, obs: PlayerObservation, equity: float) -> Decision:
        legal = obs.legal
        pot_odds = obs.pot_odds
        looseness, aggression, bluff_p = self._effective_traits(obs)
        # Call if equity clears pot odds, loosened by the personality.
        call_threshold = max(0.05, pot_odds - 0.25 * looseness)
        # Raise for value when equity clears a bar lowered by aggression.
        raise_threshold = max(0.35, 0.70 - 0.35 * aggression)
        hand = format_cards(obs.hole_cards)
        board = f" on [{format_cards(obs.board)}]" if obs.board else ""
        mood = self._mood_tag()
        stats = f"equity {equity:.0%}, pot odds {pot_odds:.0%}{mood}"

        def pack(tag: str) -> Insight:
            return Insight(
                equity=equity,
                pot_odds=pot_odds,
                call_threshold=call_threshold,
                raise_threshold=raise_threshold,
                tag=tag,
            )

        against_grudge = self._grudge_seat is not None and any(
            p.seat == self._grudge_seat for p in obs.opponents_in_hand
        )
        if against_grudge and legal.raise_type is not None and equity >= call_threshold:
            # Extra aggression against the grudge target even with a medium hand.
            target = self._bet_to(obs)
            return Decision(
                legal.raise_type,
                target,
                reasoning=(
                    f"{hand}{board}: {stats}; grudge vs seat {self._grudge_seat} "
                    f"-> {legal.raise_type} to {target}"
                ),
                insight=pack("value"),
            )

        if equity >= raise_threshold and legal.raise_type is not None:
            target = self._bet_to(obs)
            return Decision(
                legal.raise_type,
                target,
                reasoning=(
                    f"{hand}{board}: {stats} >= raise {raise_threshold:.0%} "
                    f"-> {legal.raise_type} to {target}"
                ),
                insight=pack("value"),
            )

        # Bluff: raise with a weak hand. Tilt and high bluff_frequency encourage this.
        if (
            legal.raise_type is not None
            and equity < call_threshold
            and self._rng.random() < bluff_p
        ):
            target = self._bet_to(obs)
            return Decision(
                legal.raise_type,
                target,
                reasoning=(
                    f"{hand}{board}: {stats}; bluffing ({bluff_p:.0%}) "
                    f"-> {legal.raise_type} to {target}"
                ),
                insight=pack("bluff"),
            )

        if legal.can_check:
            return Decision(
                ActionType.CHECK,
                reasoning=f"{hand}{board}: {stats} -> check",
                insight=pack("check"),
            )

        if equity >= call_threshold:
            return Decision(
                ActionType.CALL,
                reasoning=(f"{hand}{board}: {stats} >= call {call_threshold:.0%} -> call"),
                insight=pack("call"),
            )
        return Decision(
            ActionType.FOLD,
            reasoning=f"{hand}{board}: {stats} < call {call_threshold:.0%} -> fold",
            insight=pack("fold"),
        )

    def _bet_to(self, obs: PlayerObservation) -> int:
        return obs.legal.clamp_raise_to(
            obs.current_bet + max(1, int(obs.pot * self.params.bet_fraction))
        )

    def _effective_traits(self, obs: PlayerObservation) -> tuple[float, float, float]:
        looseness = self.params.looseness
        aggression = self.params.aggression
        bluff = self.params.bluff_frequency
        if self._tilt_remaining > 0:
            looseness = min(1.0, looseness + self.params.tilt_looseness_boost)
            aggression = min(1.0, aggression + self.params.tilt_aggression_boost)
            bluff = min(1.0, bluff + self.params.tilt_bluff_boost)
        if self._grudge_seat is not None and any(
            p.seat == self._grudge_seat for p in obs.opponents_in_hand
        ):
            aggression = min(1.0, aggression + self.params.grudge_aggression_boost)
        return looseness, aggression, bluff

    def _mood_tag(self) -> str:
        bits: list[str] = []
        if self._tilt_remaining > 0:
            bits.append(f"tilt {self._tilt_remaining}")
        if self._grudge_remaining > 0 and self._grudge_seat is not None:
            bits.append(f"grudge@{self._grudge_seat} {self._grudge_remaining}")
        return f" [{', '.join(bits)}]" if bits else ""

    def _talk_for_action(self, action: ActionType) -> str | None:
        if action in (ActionType.BET, ActionType.RAISE):
            event = (
                TILT
                if self._tilt_remaining > 0
                else (GRUDGE if self._grudge_remaining > 0 else RAISE)
            )
            return self._talker.maybe_say(event, chance=self.params.talk_chance)
        if action is ActionType.FOLD:
            return self._talker.maybe_say(FOLD, chance=self.params.talk_chance * 0.6)
        return None

    # ---------------------------------------------------------------- observe

    def observe(self, event: Event) -> None:
        match event:
            case HandStarted(big_blind=bb):
                self._big_blind = bb
                self._showed_down = False
                self._folded = False
                self._last_action = None
                # Decay mood at the start of each new hand so the hand that
                # triggered tilt/grudge still plays under that mood.
                if self._tilt_remaining > 0:
                    self._tilt_remaining -= 1
                if self._grudge_remaining > 0:
                    self._grudge_remaining -= 1
                    if self._grudge_remaining == 0:
                        self._grudge_seat = None
                self._talker.tick_hand()
            case PlayerActed(seat=seat, action=action) if seat == self.seat:
                self._last_action = action
                if action is ActionType.FOLD:
                    self._folded = True
            case ShowdownRevealed(seat=seat) if seat == self.seat:
                self._showed_down = True
            case PotAwarded() as pot:
                self._on_pot(pot)
            case HandEnded() as ended:
                self._on_hand_ended(ended)

    def _on_pot(self, pot: PotAwarded) -> None:
        if self.seat is None:
            return
        bb = max(self._big_blind, 1)
        if self.seat in pot.winners:
            if pot.pot_index == 0 and pot.amount >= self.params.grudge_threshold_bb * bb:
                self._queue_talk(BIG_WIN)
            return
        if self._folded:
            return
        # We contested and lost a big pot: hold a grudge against a winner.
        if pot.amount >= self.params.grudge_threshold_bb * bb and pot.winners:
            self._grudge_seat = pot.winners[0]
            self._grudge_remaining = self.params.grudge_hands
            self._queue_talk(GRUDGE)

    def _on_hand_ended(self, ended: HandEnded) -> None:
        if self.seat is None:
            return
        net = ended.net[self.seat]
        bb = max(self._big_blind, 1)
        loss_bb = -net / bb
        if loss_bb >= self.params.tilt_threshold_bb:
            self._tilt_remaining = self.params.tilt_hands
            self._pending_events.append(
                TiltStarted(
                    seat=self.seat,
                    hands_remaining=self.params.tilt_hands,
                    loss_bb=round(loss_bb, 2),
                )
            )
            self._queue_talk(TILT)
        elif self._showed_down and net < 0 and loss_bb >= self.params.grudge_threshold_bb * 0.5:
            self._queue_talk(BAD_BEAT)
        elif (
            self._last_action in (ActionType.BET, ActionType.RAISE)
            and self._showed_down
            and net < 0
        ):
            self._queue_talk(BLUFF_CAUGHT)

    def _queue_talk(self, event: str) -> None:
        line = self._talker.maybe_say(event, chance=self.params.talk_chance)
        if line is not None:
            self._pending_talk = line

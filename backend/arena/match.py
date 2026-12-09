"""Drive bots through hands on a :class:`Table`.

This is the only place where bot code and engine meet. It:

* gives each bot an observation containing only what its seat may see;
* corrects illegal decisions to the nearest legal action, then logs and
  publishes the correction;
* survives bots that crash or return garbage (they check or fold instead);
* publishes every event to listeners (a future event bus, DB, or WebSocket)
  and to each bot that is allowed to see it.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from backend.bots.base import Bot, Decision
from backend.engine.actions import Action
from backend.engine.events import (
    ActionCorrected,
    BotReasoning,
    Event,
    HandEnded,
    PotAwarded,
    TableTalk,
)
from backend.engine.observation import PlayerObservation
from backend.engine.state import GameState
from backend.engine.table import Table

logger = logging.getLogger(__name__)

EventListener = Callable[[Event], None]


@dataclass(frozen=True, slots=True)
class MatchConfig:
    starting_stack: int = 10_000
    small_blind: int = 50
    big_blind: int = 100
    seed: int = 0
    # True: every hand starts from ``starting_stack`` (cash-game style, so N
    # hands always run). False: freezeout, which stops when one player has all
    # the chips.
    reset_stacks: bool = True


@dataclass(slots=True)
class PlayerResult:
    name: str
    net_chips: int = 0
    hands_won: int = 0
    corrections: int = 0
    errors: int = 0

    def bb_per_100(self, hands: int, big_blind: int) -> float:
        """Win rate in big blinds per 100 hands, the standard poker metric."""
        return 0.0 if hands == 0 else self.net_chips / big_blind / hands * 100


@dataclass(slots=True)
class MatchResult:
    config: MatchConfig
    hands_played: int = 0
    players: list[PlayerResult] = field(default_factory=list)
    final_stacks: list[int] = field(default_factory=list)


class Match:
    def __init__(
        self,
        bots: Sequence[Bot],
        config: MatchConfig | None = None,
        listeners: Iterable[EventListener] = (),
    ) -> None:
        if len(bots) < 2:
            raise ValueError("a match needs at least two bots")
        self.bots = list(bots)
        self.config = config or MatchConfig()
        self.listeners = list(listeners)
        for seat, bot in enumerate(self.bots):
            bot.bind_seat(seat)
        self.table = Table(
            [bot.name for bot in self.bots],
            [self.config.starting_stack] * len(self.bots),
            small_blind=self.config.small_blind,
            big_blind=self.config.big_blind,
            seed=self.config.seed,
        )
        self.result = MatchResult(
            config=self.config, players=[PlayerResult(bot.name) for bot in self.bots]
        )

    def run(self, num_hands: int) -> MatchResult:
        for _ in range(num_hands):
            if not self.play_hand():
                break
        self.result.final_stacks = list(self.table.stacks)
        return self.result

    def play_hand(self) -> bool:
        """Play one hand. Returns ``False`` if a hand could not be started."""
        if self.config.reset_stacks:
            for seat in range(len(self.bots)):
                self.table.set_stack(seat, self.config.starting_stack)
        if not self.table.can_start_hand:
            return False
        state, events = self.table.start_hand()
        self._publish(events)
        while not state.is_complete:
            self._play_turn(state)
        self.table.end_hand(state)
        self.result.hands_played += 1
        return True

    def _play_turn(self, state: GameState) -> None:
        seat = state.to_act
        assert seat is not None
        bot = self.bots[seat]
        observation = state.observation_for(seat)
        decision = self._safe_decide(bot, seat, observation)

        action, note = observation.legal.correct(decision.action, decision.amount)
        if decision.reasoning:
            self._publish([BotReasoning(seat, decision.reasoning)])
        if decision.table_talk:
            self._publish([TableTalk(seat, decision.table_talk)])
        if note is not None:
            requested = str(Action(decision.action, decision.amount))
            logger.warning("%s: %s", bot.name, note)
            self.result.players[seat].corrections += 1
            self._publish([ActionCorrected(seat, requested, str(action), note)])
        self._publish(state.apply_action(action))

    def _safe_decide(self, bot: Bot, seat: int, observation: PlayerObservation) -> Decision:
        """Ask the bot. If it raises or returns something invalid, play it safe."""
        try:
            decision = bot.decide(observation)
            if not isinstance(decision, Decision):
                raise TypeError(f"decide() returned {type(decision).__name__}, not Decision")
            return decision
        except Exception as exc:  # a buggy bot must never crash the table
            logger.exception("%s failed to decide; using check/fold", bot.name)
            self.result.players[seat].errors += 1
            fallback = observation.legal.safe_default()
            return Decision(fallback.type, reasoning=f"(bot error: {exc}) -> {fallback}")

    def _publish(self, events: Iterable[Event]) -> None:
        for event in events:
            self._record(event)
            for listener in self.listeners:
                listener(event)
            for seat, bot in enumerate(self.bots):
                if event.visible_to(seat):
                    bot.observe(event)

    def _record(self, event: Event) -> None:
        if isinstance(event, HandEnded):
            for seat, delta in enumerate(event.net):
                self.result.players[seat].net_chips += delta
        elif isinstance(event, PotAwarded) and event.pot_index == 0:
            for seat in event.winners:
                self.result.players[seat].hands_won += 1

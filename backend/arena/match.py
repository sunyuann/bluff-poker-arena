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
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from backend.arena.director import Director
from backend.bots.base import Bot, Decision
from backend.bots.human_bot import HumanBot
from backend.engine.actions import Action, ActionType
from backend.engine.events import (
    ActionCorrected,
    AwaitingAction,
    BotReasoning,
    DecisionInsight,
    Event,
    HandEnded,
    Narration,
    PlayerActed,
    PlayerToAct,
    PotAwarded,
    ShowdownRevealed,
    StreetDealt,
    StreetEquities,
    TableTalk,
)
from backend.engine.observation import PlayerObservation
from backend.engine.ranges import RangeTracker
from backend.engine.runout import known_hand_equities
from backend.engine.state import GameState
from backend.engine.table import Table

logger = logging.getLogger(__name__)

EventListener = Callable[[Event], None]
# Optional spectator gate: ``kind`` is ``pre_turn`` | ``post_deal`` | ``post_action``.
BeatGate = Callable[[str], None]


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
    # Sleep after each betting action so spectators can follow the hand.
    # Leave at 0 for tests and bulk sims; live tables set this via the API.
    action_delay_s: float = 0.0
    # Preflop Monte Carlo samples for the TV equity overlay. 0 disables it
    # (tests / bulk sims). Flop+ enumerates remaining runouts exactly.
    equity_samples: int = 0
    # Publish public-information posterior ranges (13x13 grid) after every
    # action. Off for tests / bulk sims; live tables turn it on.
    track_ranges: bool = False
    # 0..1: how often the animal cast banters (see :mod:`backend.arena.director`).
    # 0 keeps tests and bulk sims silent apart from bots' own table talk.
    chatter: float = 0.0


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
        # Mutable so live tables can change pacing without rebuilding the match.
        self.action_delay_s = self.config.action_delay_s
        self.director = Director(
            [bot.name for bot in self.bots],
            humans={i for i, bot in enumerate(self.bots) if isinstance(bot, HumanBot)},
            seed=self.config.seed,
            chatter=self.config.chatter,
        )
        # Reading time for the line just spoken; the beat gate waits this long.
        self.talk_pause_s = 0.0
        self._aggressor: int | None = None
        # Live snapshot: the in-progress GameState, or None between hands.
        self.current_state: GameState | None = None
        # TableManager installs a gate for pause / step-one-action.
        self.beat_gate: BeatGate | None = None
        self._ranges = RangeTracker() if self.config.track_ranges else None

    def set_pacing(
        self, *, action_delay_s: float | None = None, chatter: float | None = None
    ) -> None:
        if action_delay_s is not None:
            self.action_delay_s = max(0.0, action_delay_s)
        if chatter is not None:
            self.director.chatter = min(1.0, max(0.0, chatter))

    @property
    def chatter(self) -> float:
        return self.director.chatter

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
        self.current_state = state
        self._aggressor = None
        try:
            self._publish(events)
            self._publish_runout(state)
            self._beat("post_deal")
            while not state.is_complete:
                self._beat("pre_turn")
                self._play_turn(state)
            self.table.end_hand(state)
            self.result.hands_played += 1
            return True
        finally:
            self.current_state = None

    def _beat(self, kind: str) -> None:
        """Spectator pacing / pause-step barrier."""
        if self.beat_gate is not None:
            self.beat_gate(kind)
            return
        if kind == "talk":
            if self.action_delay_s > 0:
                time.sleep(self.talk_pause_s)
            return
        if kind not in ("post_deal", "post_action"):
            return
        delay = self.action_delay_s
        if delay <= 0:
            return
        time.sleep(delay * (1.35 if kind == "post_deal" else 1.0))

    def _say(self, lines: Iterable[TableTalk | Narration | None]) -> None:
        """Publish each line, then hold long enough for spectators to read it."""
        for line in lines:
            if line is None:
                continue
            self._publish([line])
            # Longer lines get more air; scales with the table's pace.
            words = max(1, len(line.text.split()))
            self.talk_pause_s = min(3.2, self.action_delay_s * (0.45 + 0.09 * words))
            self._beat("talk")

    def _play_turn(self, state: GameState) -> None:
        seat = state.to_act
        assert seat is not None
        bot = self.bots[seat]
        observation = state.observation_for(seat)
        # Public "thinking" cue for spectators before the decision lands.
        self._publish([PlayerToAct(seat)])
        if isinstance(bot, HumanBot):
            self._publish([_awaiting_action(seat, observation)])
        decision = self._safe_decide(bot, seat, observation)

        action, note = observation.legal.correct(decision.action, decision.amount)
        if decision.insight is not None:
            insight = decision.insight
            self._publish(
                [
                    DecisionInsight(
                        seat=seat,
                        action=action.type.value,
                        amount=action.amount,
                        pot=observation.pot,
                        street=observation.street,
                        equity=insight.equity,
                        pot_odds=insight.pot_odds,
                        call_threshold=insight.call_threshold,
                        raise_threshold=insight.raise_threshold,
                        tag=insight.tag,
                        mix=insight.mix,
                        confidence=insight.confidence,
                        training_iterations=insight.training_iterations,
                        heat=insight.heat,
                        heat_bucket=insight.heat_bucket,
                        heat_kind=insight.heat_kind,
                        visits=insight.visits,
                        solve_iters=insight.solve_iters,
                        solve_ms=insight.solve_ms,
                        exploit_pct=insight.exploit_pct,
                        read_who=insight.read_who,
                        read_fold=insight.read_fold,
                        read_aggr=insight.read_aggr,
                        read_confidence=insight.read_confidence,
                        base_mix=insight.base_mix,
                    )
                ]
            )
        if decision.reasoning:
            self._publish([BotReasoning(seat, decision.reasoning)])
        me = observation.players[seat]
        all_in = (
            action.type in (ActionType.BET, ActionType.RAISE)
            and action.amount >= observation.legal.max_raise_to
        ) or (action.type is ActionType.CALL and observation.legal.call_amount >= me.stack)
        facing_bet = observation.legal.call_amount > 0
        if decision.table_talk:
            self._say([TableTalk(seat, decision.table_talk)])
        else:
            self._say(
                [
                    self.director.before_action(
                        seat, action.type, all_in=all_in, aggressor=self._aggressor
                    ),
                    *self.director.take_narration(),
                ]
            )
        if note is not None:
            requested = str(Action(decision.action, decision.amount))
            logger.warning("%s: %s", bot.name, note)
            self.result.players[seat].corrections += 1
            self._publish([ActionCorrected(seat, requested, str(action), note)])
        applied = state.apply_action(action)
        self._publish(applied)
        self._direct_after(state, seat, action.type, applied, all_in=all_in, facing_bet=facing_bet)
        if any(isinstance(e, (PlayerActed, StreetDealt)) for e in applied):
            folded = any(isinstance(e, PlayerActed) and e.action.value == "fold" for e in applied)
            street = any(isinstance(e, StreetDealt) for e in applied)
            if folded or street or state.is_complete:
                self._publish_runout(state)
        # Humans already paced the table by thinking; don't double-wait.
        if not isinstance(bot, HumanBot):
            self._beat("post_action")

    def _direct_after(
        self,
        state: GameState,
        seat: int,
        action: ActionType,
        applied: Sequence[Event],
        *,
        all_in: bool,
        facing_bet: bool,
    ) -> None:
        """Banter and narration after a move: all-in call, reactions, new cards, the pot."""
        director = self.director
        if action in (ActionType.BET, ActionType.RAISE):
            self._aggressor = seat
            if all_in:
                total = next((e.street_total for e in applied if isinstance(e, PlayerActed)), 0)
                self._say([director.narrate_all_in(seat, total)])
        live = [p.seat for p in state.players if p.dealt_in and not p.folded]
        self._say(director.reactions(seat, action, all_in=all_in, facing_bet=facing_bet, live=live))
        for event in applied:
            if isinstance(event, StreetDealt):
                self._aggressor = None
                self._say([director.narrate_street(event.street, event.board, state.pot)])
        if any(isinstance(e, StreetDealt) for e in applied) and not state.is_complete:
            self._say([director.on_street(live)])
        ended = next((e for e in applied if isinstance(e, HandEnded)), None)
        if ended is not None:
            shown = any(isinstance(e, ShowdownRevealed) for e in applied)
            for event in applied:
                if isinstance(event, PotAwarded):
                    self._say(
                        [director.narrate_pot(event, shown, ended.net, self.config.big_blind)]
                    )
            self._say(director.hand_over(ended.net, self.config.big_blind))

    def _publish_runout(self, state: GameState) -> None:
        if self.config.equity_samples <= 0:
            return
        live = [p for p in state.players if p.is_live and len(p.hole_cards) == 2]
        if len(live) < 2:
            return
        try:
            shares, samples, exact = known_hand_equities(
                [p.hole_cards for p in live],
                state.board,
                iterations=self.config.equity_samples,
                seed=(
                    self.config.seed + state.hand_number * 17
                    if state.hand_number
                    else self.config.seed
                ),
            )
        except ValueError:
            return
        self._publish(
            [
                StreetEquities(
                    street=state.street,
                    seats=tuple(p.seat for p in live),
                    equities=tuple(round(x, 4) for x in shares),
                    samples=samples,
                    exact=exact,
                )
            ]
        )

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
        """Record, let bots observe (and emit mood events), then notify listeners.

        Mood events such as :class:`TiltStarted` are expanded *before* listeners
        run so the hand history can include them when persistence is deferred
        until the next hand starts.
        """
        queue = list(events)
        ordered: list[Event] = []
        while queue:
            event = queue.pop(0)
            self._record(event)
            ordered.append(event)
            if self._ranges is not None:
                queue[0:0] = self._ranges.observe(event)
            for seat, bot in enumerate(self.bots):
                if event.visible_to(seat):
                    bot.observe(event)
                    drained = bot.drain_events()
                    if drained:
                        queue[0:0] = drained
        for event in ordered:
            for listener in self.listeners:
                listener(event)

    def _record(self, event: Event) -> None:
        if isinstance(event, HandEnded):
            for seat, delta in enumerate(event.net):
                self.result.players[seat].net_chips += delta
        elif isinstance(event, PotAwarded) and event.pot_index == 0:
            for seat in event.winners:
                self.result.players[seat].hands_won += 1


def _awaiting_action(seat: int, observation: PlayerObservation) -> AwaitingAction:
    from backend.engine.actions import ActionType

    legal = observation.legal
    raise_type = legal.raise_type.value if legal.raise_type is not None else None
    types: list[str] = []
    if legal.can_fold:
        types.append(ActionType.FOLD.value)
    if legal.can_check:
        types.append(ActionType.CHECK.value)
    if legal.can_call:
        types.append(ActionType.CALL.value)
    if legal.raise_type is not None:
        types.append(legal.raise_type.value)
    return AwaitingAction(
        seat=seat,
        hole_cards=observation.hole_cards,
        board=observation.board,
        street=observation.street,
        pot=observation.pot,
        to_call=observation.to_call,
        can_check=legal.can_check,
        call_amount=legal.call_amount,
        raise_type=raise_type,
        min_raise_to=legal.min_raise_to,
        max_raise_to=legal.max_raise_to,
        legal=tuple(types),
    )

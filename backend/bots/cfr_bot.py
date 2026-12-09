"""The Professor: a CFR strategy bot for heads-up play.

Loads an average strategy trained by external-sampling MCCFR on the abstract
Hold'em game. At a real table it:

* uses that strategy when only one opponent remains (true heads-up), mapping
  real bet sizes onto the nearest abstract action;
* falls back to :class:`MonteCarloBot` in multiway pots.

Almost never speaks — that is the character.
"""

from __future__ import annotations

import random
from pathlib import Path

from backend.bots.base import Bot, Decision
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.cfr.abstraction import (
    ALL_IN,
    CHECK_CALL,
    FOLD,
    abstract_actions,
    abstract_to_raise_to,
    hand_bucket,
    map_real_bet_to_abstract,
)
from backend.cfr.mccfr import play_action
from backend.cfr.trainer import StrategyStore
from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.events import Event, HandStarted, PlayerActed, StreetDealt
from backend.engine.observation import PlayerObservation, Street

_STREET_NAME = {
    Street.PREFLOP: "preflop",
    Street.FLOP: "flop",
    Street.TURN: "turn",
    Street.RIVER: "river",
}


class CFRBot(Bot):
    def __init__(
        self,
        name: str = "The Professor",
        strategy_path: str | Path | None = None,
        store: StrategyStore[str] | None = None,
        *,
        seed: int | None = None,
        fallback: MonteCarloBot | None = None,
    ) -> None:
        super().__init__(name)
        if store is None and strategy_path is None:
            raise ValueError("provide strategy_path or store")
        self.store = store if store is not None else StrategyStore.load(strategy_path)  # type: ignore[arg-type]
        self._rng = random.Random(seed)
        self._fallback = fallback or MonteCarloBot(f"{name}-fallback", iterations=1_000, seed=seed)
        self._street_histories: list[tuple[str, ...]] = []
        self._history: list[str] = []
        self._street = "preflop"
        self._button = 0
        # Map real seats -> abstract players (0 = button/SB, 1 = BB) each hand.
        self._abs_of: dict[int, int] = {}

    def decide(self, observation: PlayerObservation) -> Decision:
        if self.seat is None:
            self.bind_seat(observation.seat)
        if len(observation.opponents_in_hand) != 1:
            decision = self._fallback.decide(observation)
            return Decision(
                decision.action,
                decision.amount,
                reasoning=f"[multiway fallback] {decision.reasoning}",
                table_talk=None,
            )
        return self._decide_hu(observation)

    def _decide_hu(self, obs: PlayerObservation) -> Decision:
        legal = obs.legal
        me = obs.me
        to_call = legal.call_amount
        can_raise = legal.raise_type is not None
        actions = abstract_actions(
            to_call=to_call, stack=me.stack, pot=obs.pot, can_raise=can_raise
        )
        info = self._info_set(obs)
        choice = play_action(self.store, info, actions, self._rng)
        hand = format_cards(obs.hole_cards)
        board = f" on [{format_cards(obs.board)}]" if obs.board else ""
        prefix = f"{hand}{board}: CFR[{choice}]"

        if choice == FOLD:
            return Decision(ActionType.FOLD, reasoning=f"{prefix} -> fold")
        if choice == CHECK_CALL:
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            return Decision(action, reasoning=f"{prefix} -> {action}")

        assert legal.raise_type is not None
        raise_to = abstract_to_raise_to(
            choice,
            street_bet=me.street_bet,
            to_call=to_call,
            stack=me.stack,
            pot=obs.pot,
        )
        raise_to = legal.clamp_raise_to(raise_to)
        return Decision(
            legal.raise_type,
            raise_to,
            reasoning=f"{prefix} -> {legal.raise_type} to {raise_to}",
        )

    def _info_set(self, obs: PlayerObservation) -> str:
        assert self.seat is not None
        bucket = hand_bucket(obs.hole_cards, obs.board)
        prior = "|".join("/".join(h) for h in self._street_histories)
        current = "/".join(self._history)
        street = _STREET_NAME.get(obs.street, "preflop")
        abs_seat = self._abs_of.get(self.seat, 0)
        return f"p{abs_seat}|{street}|b{bucket}|{prior}|{current}"

    def observe(self, event: Event) -> None:
        self._fallback.observe(event)
        match event:
            case HandStarted(button=button, dealt_in=dealt):
                self._street_histories = []
                self._history = []
                self._street = "preflop"
                self._button = button
                # Heads-up abstract seats: button=0, other=1. With more seats
                # we only consult the strategy once the pot is heads-up; the
                # remaining opponent is labelled 1.
                self._abs_of = {button: 0}
                others = [s for s in dealt if s != button]
                for i, seat in enumerate(others):
                    self._abs_of[seat] = 1 if len(others) == 1 else i + 1
            case StreetDealt(street=street):
                if self._history:
                    self._street_histories.append(tuple(self._history))
                self._history = []
                self._street = _STREET_NAME.get(street, self._street)
            case PlayerActed() as acted:
                self._on_action(acted)

    def _on_action(self, event: PlayerActed) -> None:
        if event.action is ActionType.FOLD:
            label = FOLD
        elif event.action in (ActionType.CHECK, ActionType.CALL):
            label = CHECK_CALL
        elif event.all_in:
            label = ALL_IN
        else:
            # Map the raise-to amount onto the nearest abstract size. Using the
            # post-action pot is approximate but stable enough for lookup.
            label = map_real_bet_to_abstract(
                event.street_total,
                street_bet=0,
                to_call=0,
                stack=max(event.street_total, 1),
                pot=max(event.pot - event.added, 1),
            )
        abs_seat = self._abs_of.get(event.seat, event.seat)
        self._history.append(f"{abs_seat}:{label}")

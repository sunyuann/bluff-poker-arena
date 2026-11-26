"""A simple, explainable rule-based bot.

Preflop: Chen formula thresholds. Postflop: coarse made-hand buckets (no draws,
no equity simulation; that arrives with the Monte Carlo bot in Phase 2).
"""

from __future__ import annotations

from backend.bots.base import Bot, Decision
from backend.bots.strength import MadeHand, chen_score, read_postflop
from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.observation import PlayerObservation, Street


class RuleBot(Bot):
    """Plays a fixed, tight strategy.

    Preflop it raises strong hands (Chen score of at least ``raise_threshold``),
    calls playable ones, and otherwise checks or folds. Postflop it bets strong
    made hands for value, plays top pair carefully, and gives up with nothing.
    """

    def __init__(
        self,
        name: str = "RuleBot",
        *,
        raise_threshold: int = 10,
        call_threshold: int = 7,
        bet_fraction: float = 0.66,
    ) -> None:
        super().__init__(name)
        self.raise_threshold = raise_threshold
        self.call_threshold = call_threshold
        self.bet_fraction = bet_fraction

    def decide(self, observation: PlayerObservation) -> Decision:
        if observation.street == Street.PREFLOP:
            return self._preflop(observation)
        return self._postflop(observation)

    def _preflop(self, obs: PlayerObservation) -> Decision:
        score = chen_score(obs.hole_cards)
        hand = format_cards(obs.hole_cards)
        legal = obs.legal
        if score >= self.raise_threshold and legal.raise_type is not None:
            # Standard open: 3 big blinds, or 3x the current bet when re-raising.
            target = legal.clamp_raise_to(3 * max(obs.current_bet, obs.big_blind))
            return Decision(
                legal.raise_type,
                target,
                reasoning=f"{hand}: Chen {score} >= {self.raise_threshold} -> raise to {target}",
            )
        if score >= self.call_threshold or legal.can_check:
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            if score >= self.call_threshold:
                why = f"Chen {score} >= {self.call_threshold}"
            else:
                why = f"Chen {score} is weak but checking is free"
            return Decision(action, reasoning=f"{hand}: {why} -> {action}")
        return Decision(
            ActionType.FOLD,
            reasoning=f"{hand}: Chen {score} < {self.call_threshold} -> fold",
        )

    def _postflop(self, obs: PlayerObservation) -> Decision:
        read = read_postflop(obs.hole_cards, obs.board)
        legal = obs.legal
        prefix = f"{read.description} ({read.bucket.name.lower().replace('_', ' ')})"
        value_bet = legal.clamp_raise_to(obs.current_bet + int(obs.pot * self.bet_fraction))

        if read.bucket == MadeHand.STRONG and legal.raise_type is not None:
            return Decision(
                legal.raise_type,
                value_bet,
                reasoning=f"{prefix}: strong hand -> {legal.raise_type} to {value_bet}",
            )
        if read.bucket == MadeHand.TOP_PAIR:
            if legal.can_check and legal.raise_type is not None:
                return Decision(
                    legal.raise_type,
                    value_bet,
                    reasoning=f"{prefix}: bet for value/protection -> {value_bet}",
                )
            if legal.can_check or obs.pot_odds <= 0.35:
                action = ActionType.CHECK if legal.can_check else ActionType.CALL
                return Decision(
                    action, reasoning=f"{prefix}: pot odds {obs.pot_odds:.0%} -> {action}"
                )
            return Decision(
                ActionType.FOLD,
                reasoning=f"{prefix}: pot odds {obs.pot_odds:.0%} too expensive -> fold",
            )
        if read.bucket == MadeHand.STRONG or legal.can_check:
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            return Decision(action, reasoning=f"{prefix} -> {action}")
        if read.bucket == MadeHand.WEAK_PAIR and obs.pot_odds <= 0.2:
            return Decision(
                ActionType.CALL, reasoning=f"{prefix}: cheap at {obs.pot_odds:.0%} -> call"
            )
        return Decision(ActionType.FOLD, reasoning=f"{prefix}: facing a bet with little -> fold")

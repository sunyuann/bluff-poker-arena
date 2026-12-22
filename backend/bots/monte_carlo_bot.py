"""A bot that compares Monte Carlo equity to pot odds.

The decision rule is the classic break-even calculation:

    equity > pot_odds  ->  call (or check for free)
    equity >> pot_odds ->  bet / raise for value
    otherwise          ->  fold (or check)

``pot_odds`` is the fraction of the final pot that a call would contribute:
``to_call / (pot + to_call)``. When equity exceeds that, calling has positive
expected value against random opponent hands. That assumption is naive — real
opponents have ranges — but it is the right foundation for the personality
bots that wrap this core, and it produces the reasoning the table shows
("equity 34%, pot odds 25% -> call").
"""

from __future__ import annotations

from backend.bots.base import Bot, Decision, Insight
from backend.bots.equity import EquityEstimate, estimate_equity
from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.observation import PlayerObservation


class MonteCarloBot(Bot):
    """Plays by comparing estimated equity to pot odds.

    Parameters
    ----------
    iterations:
        Monte Carlo samples per decision. 2_000 is about 10-20 ms and accurate
        enough for a table bot; raise it for offline analysis.
    raise_equity:
        Minimum equity to bet or raise for value when raising is legal.
    bet_fraction:
        Size of a value bet as a fraction of the current pot (added on top of
        the current bet when raising).
    seed:
        Optional seed for reproducible decisions (tests and replays).
    """

    def __init__(
        self,
        name: str = "MonteCarlo",
        *,
        iterations: int = 2_000,
        raise_equity: float = 0.55,
        bet_fraction: float = 0.66,
        seed: int | None = None,
    ) -> None:
        super().__init__(name)
        if not 0.0 < raise_equity <= 1.0:
            raise ValueError("raise_equity must be in (0, 1]")
        if bet_fraction <= 0:
            raise ValueError("bet_fraction must be positive")
        self.iterations = iterations
        self.raise_equity = raise_equity
        self.bet_fraction = bet_fraction
        self.seed = seed
        self._decision_count = 0

    def decide(self, observation: PlayerObservation) -> Decision:
        opponents = max(1, len(observation.opponents_in_hand))
        estimate = self._estimate(observation, opponents)
        return self._decide_from_equity(observation, estimate)

    def _estimate(self, obs: PlayerObservation, opponents: int) -> EquityEstimate:
        seed = None if self.seed is None else self.seed + self._decision_count
        self._decision_count += 1
        return estimate_equity(
            obs.hole_cards,
            obs.board,
            opponents=opponents,
            iterations=self.iterations,
            seed=seed,
        )

    def _decide_from_equity(self, obs: PlayerObservation, estimate: EquityEstimate) -> Decision:
        legal = obs.legal
        equity = estimate.equity
        pot_odds = obs.pot_odds
        hand = format_cards(obs.hole_cards)
        board = f" on [{format_cards(obs.board)}]" if obs.board else ""
        stats = f"equity {equity:.0%}, pot odds {pot_odds:.0%}"
        base = Insight(
            equity=equity,
            pot_odds=pot_odds,
            call_threshold=pot_odds,
            raise_threshold=self.raise_equity,
        )

        # Strong enough to bet / raise for value.
        if equity >= self.raise_equity and legal.raise_type is not None:
            target = legal.clamp_raise_to(
                obs.current_bet + max(1, int(obs.pot * self.bet_fraction))
            )
            return Decision(
                legal.raise_type,
                target,
                reasoning=(
                    f"{hand}{board}: {stats} >= raise threshold {self.raise_equity:.0%} "
                    f"-> {legal.raise_type} to {target}"
                ),
                insight=Insight(
                    equity=base.equity,
                    pot_odds=base.pot_odds,
                    call_threshold=base.call_threshold,
                    raise_threshold=base.raise_threshold,
                    tag="value",
                ),
            )

        # Free check when we are not betting.
        if legal.can_check:
            return Decision(
                ActionType.CHECK,
                reasoning=f"{hand}{board}: {stats} -> check",
                insight=Insight(
                    equity=base.equity,
                    pot_odds=base.pot_odds,
                    call_threshold=base.call_threshold,
                    raise_threshold=base.raise_threshold,
                    tag="check",
                ),
            )

        # Facing a bet: call when equity covers pot odds.
        if equity >= pot_odds:
            return Decision(
                ActionType.CALL,
                reasoning=f"{hand}{board}: {stats} -> call",
                insight=Insight(
                    equity=base.equity,
                    pot_odds=base.pot_odds,
                    call_threshold=base.call_threshold,
                    raise_threshold=base.raise_threshold,
                    tag="call",
                ),
            )
        return Decision(
            ActionType.FOLD,
            reasoning=f"{hand}{board}: {stats} -> fold",
            insight=Insight(
                equity=base.equity,
                pot_odds=base.pot_odds,
                call_threshold=base.call_threshold,
                raise_threshold=base.raise_threshold,
                tag="fold",
            ),
        )

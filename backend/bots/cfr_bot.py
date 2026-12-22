"""The Professor: a CFR strategy bot for heads-up play.

Loads an average strategy trained by external-sampling MCCFR on the abstract
Hold'em game. At a real table it:

* uses that strategy (the *blueprint*) when only one opponent remains (true
  heads-up), mapping real bet sizes onto the nearest abstract action;
* on the **river** instead *re-solves* the subgame live: it keeps a Bayesian
  range for both players (:mod:`backend.engine.ranges`), then runs CFR+ over the
  exact board, pot and stacks (:mod:`backend.cfr.river_solver`);
* in multiway pots measures its equity against each opponent's *inferred*
  range (:mod:`backend.bots.range_equity`), falling back to random-hand
  equity only if no range is available.

Every decision publishes a strategy *heat map* (what the bot would do with each
hand bucket at this exact spot) so the UI can show the whole strategy, not just
the sampled action.

Almost never speaks — that is the character.
"""

from __future__ import annotations

import random
from collections.abc import Hashable
from dataclasses import dataclass
from pathlib import Path

from backend.bots.base import Bot, Decision, Insight
from backend.bots.exploit import exploit
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.bots.opponent_model import BASE_AGGR, BASE_FOLD, OpponentModel, Profile
from backend.bots.range_equity import range_equity
from backend.cfr.abstraction import (
    ALL_IN,
    CHECK_CALL,
    FOLD,
    POSTFLOP_BUCKETS,
    PREFLOP_BUCKETS,
    abstract_actions,
    abstract_to_raise_to,
    hand_bucket,
    map_real_bet_to_abstract,
)
from backend.cfr.river_solver import RiverSolution, RiverSpot, solve_river
from backend.cfr.trainer import StrategyStore
from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.events import BlindPosted, Event, HandStarted, PlayerActed, StreetDealt
from backend.engine.observation import PlayerObservation, Street
from backend.engine.ranges import COMBOS, NUM_COMBOS, ActionStyle, RangeTracker, combo_index

_STREET_NAME = {
    Street.PREFLOP: "preflop",
    Street.FLOP: "flop",
    Street.TURN: "turn",
    Street.RIVER: "river",
}

RIVER_BUCKETS = 16
RIVER_ITERATIONS = 300
MULTIWAY_SAMPLES = 700
MULTIWAY_RAISE_EQUITY = 0.58
# Below this much training mass an info set is treated as "never trained".
MIN_BLUEPRINT_VISITS = 20.0
# Actions the blueprint plays less often than this are noise from limited
# training, not strategy. Dropping them ("purification") stops stray jams.
PURIFY_BELOW = 0.08


def _purified(
    stored_actions: tuple[Hashable, ...], stored_probs: list[float], legal: tuple[str, ...]
) -> list[float] | None:
    """Blueprint probabilities for the legal actions, minus the noisy tail.

    Returns ``None`` if the stored strategy shares no action with ``legal``.
    """
    index = {a: i for i, a in enumerate(stored_actions)}
    probs = [stored_probs[index[a]] if a in index else 0.0 for a in legal]
    mass = sum(probs)
    if mass <= 0:
        return None
    probs = [p / mass for p in probs]
    kept = [p if p >= PURIFY_BELOW else 0.0 for p in probs]
    if sum(kept) <= 0:  # perfectly flat strategy over many actions: keep as is
        return probs
    total = sum(kept)
    return [p / total for p in kept]


def _sample_index(probs: list[float], rng: random.Random) -> int:
    roll = rng.random()
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        if roll < acc:
            return i
    return max(range(len(probs)), key=probs.__getitem__)


def heat_row(labels: tuple[str, ...], probs: list[float]) -> tuple[float, float, float]:
    """Collapse an action distribution into (fold, passive, aggressive)."""
    fold = passive = aggr = 0.0
    for label, p in zip(labels, probs, strict=True):
        if label == FOLD or label == "fold":
            fold += p
        elif label in (CHECK_CALL, "check", "call"):
            passive += p
        else:
            aggr += p
    total = fold + passive + aggr
    if total <= 0:
        return (0.0, 0.0, 0.0)
    return (round(fold / total, 4), round(passive / total, 4), round(aggr / total, 4))


READ_SHOWN_AT = 0.5  # confidence needed before a read is mentioned in the reasoning
RAISE_SHIFT = 0.25  # raise-equity change per unit of fold-rate difference


@dataclass(frozen=True, slots=True)
class _Read:
    profile: Profile
    note: str
    raise_shift: float
    who: str
    fold: float
    aggr: float
    trust: float


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


class CFRBot(Bot):
    def __init__(
        self,
        name: str = "The Professor",
        strategy_path: str | Path | None = None,
        store: StrategyStore[str] | None = None,
        *,
        seed: int | None = None,
        fallback: MonteCarloBot | None = None,
        resolve_river: bool = True,
        adaptive: bool = True,
    ) -> None:
        super().__init__(name)
        if store is None and strategy_path is None:
            raise ValueError("provide strategy_path or store")
        self.store = store if store is not None else StrategyStore.load(strategy_path)  # type: ignore[arg-type]
        self._rng = random.Random(seed)
        self._fallback = fallback or MonteCarloBot(f"{name}-fallback", iterations=1_000, seed=seed)
        self.resolve_river = resolve_river
        self.adaptive = adaptive
        self._model = OpponentModel()
        self._tracker = RangeTracker(self._style_of if adaptive else None)
        self._street_histories: list[tuple[str, ...]] = []
        self._history: list[str] = []
        self._street = "preflop"
        self._button = 0
        # Map real seats -> abstract players (0 = button/SB, 1 = BB) each hand.
        self._abs_of: dict[int, int] = {}
        # Chips behind and wagered this street, per seat, so a raise can be
        # labelled with the same size the training game would have used.
        self._stacks: dict[int, int] = {}
        self._bets: dict[int, int] = {}

    def decide(self, observation: PlayerObservation) -> Decision:
        if self.seat is None:
            self.bind_seat(observation.seat)
        if len(observation.opponents_in_hand) != 1:
            return self._decide_by_ranges(observation, "multiway")
        if self.resolve_river and observation.street is Street.RIVER:
            resolved = self._decide_river(observation)
            if resolved is not None:
                return resolved
        return self._decide_hu(observation)

    # ------------------------------------------------------------- multiway

    def _decide_by_ranges(self, obs: PlayerObservation, why: str) -> Decision:
        """Equity against each opponent's inferred range, not random hands.

        Used when the blueprint has nothing reliable to say: with 3+ players
        (it only knows heads-up play) or in a heads-up spot it never trained on.
        Fox asks a different question: given what every opponent's actions say
        about their cards (the Bayesian ranges), how often do I win? It then
        needs a stronger hand to raise the more opponents there are.
        """
        ranges = [self._tracker.range_of(o.seat) for o in obs.opponents_in_hand]
        if any(r is None for r in ranges):
            return self._decide_fallback(obs, why)
        try:
            estimate = range_equity(
                obs.hole_cards,
                obs.board,
                [r for r in ranges if r is not None],
                iterations=MULTIWAY_SAMPLES,
                seed=self._rng.randrange(1 << 30),
            )
        except ValueError:
            return self._decide_fallback(obs, why)

        opponents = len(ranges)
        raise_equity = min(0.78, MULTIWAY_RAISE_EQUITY + 0.05 * (opponents - 1))
        read = self._read(obs)
        if read is not None:
            raise_equity = min(0.85, max(0.40, raise_equity + read.raise_shift))
        core = MonteCarloBot(f"{self.name}-ranges", raise_equity=raise_equity)
        decision = core._decide_from_equity(obs, estimate)
        base = decision.insight
        insight = Insight(
            equity=estimate.equity,
            pot_odds=obs.pot_odds,
            call_threshold=obs.pot_odds,
            raise_threshold=raise_equity,
            tag="ranges",
            mix=base.mix if base is not None else (),
            read_who=read.who if read else "",
            read_fold=round(read.fold, 4) if read else None,
            read_aggr=round(read.aggr, 4) if read else None,
            read_confidence=round(read.trust, 3) if read else None,
        )
        return Decision(
            decision.action,
            decision.amount,
            reasoning=(
                f"[{why}, vs {opponents} inferred range{'s' if opponents > 1 else ''}"
                f"{read.note if read else ''}] "
                f"{decision.reasoning}"
            ),
            table_talk=None,
            insight=insight,
        )

    def _decide_fallback(self, obs: PlayerObservation, why: str = "multiway") -> Decision:
        """Last resort when no range is available: equity against random hands."""
        decision = self._fallback.decide(obs)
        insight = decision.insight
        if insight is not None:
            insight = Insight(
                equity=insight.equity,
                pot_odds=insight.pot_odds,
                call_threshold=insight.call_threshold,
                raise_threshold=insight.raise_threshold,
                tag="fallback",
                mix=insight.mix,
            )
        return Decision(
            decision.action,
            decision.amount,
            reasoning=f"[{why} fallback] {decision.reasoning}",
            table_talk=None,
            insight=insight,
        )

    # ------------------------------------------------------------ blueprint

    def _decide_hu(self, obs: PlayerObservation) -> Decision:
        legal = obs.legal
        me = obs.me
        to_call = legal.call_amount
        can_raise = legal.raise_type is not None
        actions = abstract_actions(
            to_call=to_call, stack=me.stack, pot=obs.pot, can_raise=can_raise
        )
        bucket = hand_bucket(obs.hole_cards, obs.board)
        info = self._info_set(obs, bucket)
        node = self.store.nodes.get(info)
        # A spot the blueprint never trained on (e.g. the opponent 4-bets, which
        # the training game does not allow) has no strategy to follow. Guessing
        # at random there makes Fox jam junk, so think it through instead.
        if node is None or sum(node.strategy_sum) < MIN_BLUEPRINT_VISITS:
            return self._decide_by_ranges(obs, "off-blueprint")
        probs = _purified(node.actions, node.average_strategy(), actions)
        if probs is None:
            return self._decide_by_ranges(obs, "off-blueprint")
        base_mix = tuple((str(a), round(p, 4)) for a, p in zip(actions, probs, strict=True))
        read = self._read(obs)
        if read is not None:
            buckets = PREFLOP_BUCKETS if not obs.board else POSTFLOP_BUCKETS
            probs = exploit(
                actions,
                probs,
                read.profile,
                street=obs.street,
                strength=(bucket + 0.5) / buckets,
                stack=me.stack,
                pot_after_call=obs.pot + to_call,
            )
        mix = tuple((str(a), round(p, 4)) for a, p in zip(actions, probs, strict=True))
        choice = actions[_sample_index(probs, self._rng)]
        hand = format_cards(obs.hole_cards)
        board = f" on [{format_cards(obs.board)}]" if obs.board else ""
        tag = read.note if read and read.profile.confidence >= READ_SHOWN_AT else ""
        prefix = f"{hand}{board}: CFR[{choice}]{tag}"
        chosen_p = next((p for a, p in mix if a == choice), max((p for _, p in mix), default=0.0))
        heat = self._blueprint_heat(obs, actions)
        insight = Insight(
            tag="cfr",
            mix=mix,
            pot_odds=obs.pot_odds,
            confidence=round(float(chosen_p), 4),
            training_iterations=int(self.store.iterations),
            heat=heat,
            heat_bucket=bucket,
            heat_kind="blueprint-postflop" if obs.board else "blueprint-preflop",
            visits=round(float(sum(node.strategy_sum)), 2),
            read_who=read.who if read else "",
            read_fold=round(read.fold, 4) if read else None,
            read_aggr=round(read.aggr, 4) if read else None,
            read_confidence=round(read.trust, 3) if read else None,
            base_mix=base_mix if read else (),
        )

        if choice == FOLD:
            return Decision(ActionType.FOLD, reasoning=f"{prefix} -> fold", insight=insight)
        if choice == CHECK_CALL:
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            return Decision(action, reasoning=f"{prefix} -> {action}", insight=insight)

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
            insight=insight,
        )

    # --------------------------------------------------------- opponent reads

    def _read(self, obs: PlayerObservation) -> _Read | None:
        """What we have learned about the opponents still in this hand.

        With several opponents the reads are averaged. ``None`` when adaptation
        is off or there is no evidence yet, so callers behave exactly as before.
        """
        if not self.adaptive or not obs.opponents_in_hand:
            return None
        profiles = [self._model.profile(o.seat) for o in obs.opponents_in_hand]
        trust = min(p.confidence for p in profiles)
        if trust <= 0:
            return None
        street = obs.street
        fold = sum(p.fold_to_aggression(street) for p in profiles) / len(profiles)
        aggr = sum(p.aggression(street) for p in profiles) / len(profiles)
        lead = max(profiles, key=lambda p: p.confidence)
        names = {o.seat: o.name for o in obs.opponents_in_hand}
        who = names[obs.opponents_in_hand[0].seat] if len(names) == 1 else "the table"
        note = f" (reads {who}: folds {fold:.0%} to bets, bets {aggr:.0%})"
        # A folder is robbed by raising more often (lower bar); a caller needs more.
        shift = (
            -RAISE_SHIFT * trust * (fold - BASE_FOLD["pre" if street is Street.PREFLOP else "post"])
        )
        return _Read(
            profile=lead,
            note=note,
            raise_shift=shift,
            who=who,
            fold=fold,
            aggr=aggr,
            trust=trust,
        )

    def _style_of(self, seat: int, street: Street) -> ActionStyle | None:
        """How this seat's actions differ from the population model (for ranges)."""
        profile = self._model.profile(seat)
        trust = profile.confidence
        if trust <= 0:
            return None
        key = "pre" if street is Street.PREFLOP else "post"
        aggr, fold = profile.aggression(street), profile.fold_to_aggression(street)
        scale = _clamp(aggr / BASE_AGGR[key], 0.5, 3.0)
        return ActionStyle(
            bluff_scale=1.0 + trust * (scale - 1.0),
            bet_shift=trust * _clamp(-0.5 * (aggr - BASE_AGGR[key]), -0.2, 0.12),
            call_shift=trust * _clamp(0.5 * (fold - BASE_FOLD[key]), -0.15, 0.2),
        )

    def _blueprint_heat(
        self, obs: PlayerObservation, actions: tuple[str, ...]
    ) -> tuple[tuple[float, ...], ...]:
        """Strategy at this spot for every hand bucket (fold, passive, aggressive)."""
        buckets = PREFLOP_BUCKETS if not obs.board else POSTFLOP_BUCKETS
        rows: list[tuple[float, ...]] = []
        for b in range(buckets):
            node = self.store.nodes.get(self._info_set(obs, b))
            if node is None:
                rows.append((0.0, 0.0, 0.0))
                continue
            labels = tuple(str(a) for a in node.actions)
            rows.append(heat_row(labels, node.average_strategy()))
        return tuple(rows)

    def _info_set(self, obs: PlayerObservation, bucket: int | None = None) -> str:
        assert self.seat is not None
        if bucket is None:
            bucket = hand_bucket(obs.hole_cards, obs.board)
        prior = "|".join("/".join(h) for h in self._street_histories)
        current = "/".join(self._history)
        street = _STREET_NAME.get(obs.street, "preflop")
        abs_seat = self._abs_of.get(self.seat, 0)
        return f"p{abs_seat}|{street}|b{bucket}|{prior}|{current}"

    # --------------------------------------------------------- river re-solve

    def _decide_river(self, obs: PlayerObservation) -> Decision | None:
        """Re-solve the river subgame against the opponent's inferred range."""
        if len(obs.board) != 5 or len(obs.hole_cards) != 2:
            return None
        me = obs.me
        opp = obs.opponents_in_hand[0]
        hero_range = self._tracker.range_of(me.seat)
        villain_range = self._tracker.range_of(opp.seat)
        if hero_range is None or villain_range is None:
            return None

        mine = {int(c) for c in obs.hole_cards}
        villain_range = [
            0.0 if (int(a) in mine or int(b) in mine) else w
            for w, (a, b) in zip(villain_range, COMBOS, strict=True)
        ]
        if sum(villain_range) <= 0:
            return None
        my_combo = combo_index(int(obs.hole_cards[0]), int(obs.hole_cards[1]))
        # The solver needs this exact hand to exist in our own range.
        hero_range[my_combo] = max(hero_range[my_combo], 1.0 / NUM_COMBOS)

        street_history = [r for r in obs.history if r.street is Street.RIVER]
        spot = RiverSpot(
            pot=obs.pot,
            hero_bet=me.street_bet,
            villain_bet=opp.street_bet,
            hero_stack=me.stack,
            villain_stack=opp.stack,
            big_blind=obs.big_blind,
            villain_checked=any(
                r.seat == opp.seat and r.action is ActionType.CHECK for r in street_history
            ),
            raises_so_far=sum(
                1 for r in street_history if r.action in (ActionType.BET, ActionType.RAISE)
            ),
        )
        try:
            solution = solve_river(
                obs.board,
                hero_range,
                villain_range,
                spot,
                buckets=RIVER_BUCKETS,
                iterations=RIVER_ITERATIONS,
                time_budget_s=2.5,
            )
            probs = solution.probs_for(my_combo)
        except (ValueError, ZeroDivisionError):
            return None
        return self._river_decision(obs, solution, probs, my_combo)

    def _river_decision(
        self,
        obs: PlayerObservation,
        solution: RiverSolution,
        probs: list[float],
        my_combo: int,
    ) -> Decision:
        legal = obs.legal
        index = _sample(probs, self._rng)
        label, raise_to = solution.actions[index]
        bucket = solution.bucket_of_combo[my_combo]
        mix = tuple(
            (name, round(p, 4)) for (name, _), p in zip(solution.actions, probs, strict=True)
        )
        labels = tuple(name for name, _ in solution.actions)
        heat = tuple(heat_row(labels, row) for row in solution.strategy)
        insight = Insight(
            tag="resolve",
            mix=mix,
            pot_odds=obs.pot_odds,
            confidence=round(probs[index], 4),
            heat=heat,
            heat_bucket=bucket,
            heat_kind="river-resolve",
            solve_iters=solution.iterations,
            solve_ms=round(solution.elapsed_ms, 1),
            exploit_pct=round(solution.exploit_pct, 3),
        )
        hand = format_cards(obs.hole_cards)
        prefix = (
            f"{hand} on [{format_cards(obs.board)}]: river re-solve "
            f"({solution.iterations} CFR+ iters, exploit {solution.exploit_pct:.2f}% pot)"
            f"[{label}]"
        )
        if label == "fold":
            return Decision(ActionType.FOLD, reasoning=f"{prefix} -> fold", insight=insight)
        if label == "check":
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            return Decision(action, reasoning=f"{prefix} -> {action}", insight=insight)
        if label == "call":
            action = ActionType.CALL if legal.can_call else ActionType.CHECK
            return Decision(action, reasoning=f"{prefix} -> {action}", insight=insight)
        if legal.raise_type is None:
            action = ActionType.CHECK if legal.can_check else ActionType.CALL
            return Decision(action, reasoning=f"{prefix} -> {action}", insight=insight)
        amount = legal.clamp_raise_to(raise_to)
        return Decision(
            legal.raise_type,
            amount,
            reasoning=f"{prefix} -> {legal.raise_type} to {amount}",
            insight=insight,
        )

    # ----------------------------------------------------------- bookkeeping

    def observe(self, event: Event) -> None:
        self._fallback.observe(event)
        # Tracker first, then the opponent model: each action is read using what
        # we knew *before* it, so a bet never vouches for itself.
        self._tracker.observe(event)
        self._model.observe(event)
        match event:
            case HandStarted(button=button, dealt_in=dealt, stacks=stacks):
                self._street_histories = []
                self._history = []
                self._stacks = {seat: stacks[seat] for seat in dealt}
                self._bets = dict.fromkeys(dealt, 0)
                self._street = "preflop"
                self._button = button
                # Heads-up abstract seats: button=0, other=1. With more seats
                # we only consult the strategy once the pot is heads-up; the
                # remaining opponent is labelled 1.
                self._abs_of = {button: 0}
                others = [s for s in dealt if s != button]
                for i, seat in enumerate(others):
                    self._abs_of[seat] = 1 if len(others) == 1 else i + 1
            case BlindPosted(seat=seat, amount=amount):
                self._stacks[seat] = self._stacks.get(seat, 0) - amount
                self._bets[seat] = self._bets.get(seat, 0) + amount
            case StreetDealt(street=street):
                self._bets = dict.fromkeys(self._bets, 0)
                if self._history:
                    self._street_histories.append(tuple(self._history))
                self._history = []
                self._street = _STREET_NAME.get(street, self._street)
            case PlayerActed() as acted:
                self._on_action(acted)

    def _on_action(self, event: PlayerActed) -> None:
        seat = event.seat
        stack = self._stacks.get(seat, 0)
        bet = self._bets.get(seat, 0)
        to_call = max(0, max(self._bets.values(), default=0) - bet)
        if event.action is ActionType.FOLD:
            label = FOLD
        elif event.action in (ActionType.CHECK, ActionType.CALL):
            label = CHECK_CALL
        elif event.all_in:
            label = ALL_IN
        else:
            # Same quantities the training game used when it sized this raise:
            # the raiser's own stack and street bet, and the pot before acting.
            label = map_real_bet_to_abstract(
                event.street_total,
                street_bet=bet,
                to_call=to_call,
                stack=max(stack, 1),
                pot=max(event.pot - event.added, 1),
            )
        self._stacks[seat] = stack - event.added
        self._bets[seat] = event.street_total
        abs_seat = self._abs_of.get(seat, seat)
        self._history.append(f"{abs_seat}:{label}")


def _sample(probs: list[float], rng: random.Random) -> int:
    pick = rng.random() * sum(probs)
    cumulative = 0.0
    for i, prob in enumerate(probs):
        cumulative += prob
        if pick <= cumulative:
            return i
    return len(probs) - 1

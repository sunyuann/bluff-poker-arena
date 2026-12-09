"""Abstract heads-up No-Limit Hold'em game tree for MCCFR training.

The state holds real cards so utilities are exact at showdown, but information
sets only expose equity buckets and the abstract action history. Betting is
restricted to the abstract sizes in :mod:`backend.cfr.abstraction`, and each
street allows a limited number of raises so the tree stays trainable.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from backend.cfr.abstraction import (
    CHECK_CALL,
    FOLD,
    abstract_actions,
    abstract_to_raise_to,
    hand_bucket,
)
from backend.cfr.game import CHANCE
from backend.engine.cards import FULL_DECK, Card
from backend.engine.evaluator import evaluate

MAX_RAISES_PER_STREET = 2
STREETS = ("preflop", "flop", "turn", "river")
BOARD_CARDS = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}


@dataclass(frozen=True, slots=True)
class AbsPlayer:
    stack: int
    street_bet: int
    folded: bool
    all_in: bool


@dataclass(frozen=True, slots=True)
class AbsState:
    street: str
    button: int  # 0 or 1; button = SB in heads-up, acts first preflop
    pot: int
    current_bet: int
    raises: int
    board: tuple[Card, ...]
    holes: tuple[tuple[Card, ...], ...]  # empty until dealt
    buckets: tuple[int, int]  # equity bucket per player; refreshed when cards change
    players: tuple[AbsPlayer, AbsPlayer]
    history: tuple[str, ...]  # abstract actions this street, tagged with actor
    to_act: int  # 0, 1, or CHANCE
    done: bool
    street_histories: tuple[tuple[str, ...], ...]  # one tuple per completed street


@dataclass(frozen=True, slots=True)
class HoldEmConfig:
    starting_stack: int = 20  # in chips; blinds 1/2 -> 10 BB deep by default
    small_blind: int = 1
    big_blind: int = 2


class AbstractHoldEm:
    """Two-player abstract Hold'em implementing the CFR :class:`Game` protocol."""

    num_players = 2

    def __init__(self, config: HoldEmConfig | None = None, seed: int = 0) -> None:
        self.config = config or HoldEmConfig()
        self._rng = random.Random(seed)

    def initial_state(self) -> AbsState:
        cfg = self.config
        return AbsState(
            street="preflop",
            button=0,
            pot=0,
            current_bet=0,
            raises=0,
            board=(),
            holes=(),
            buckets=(-1, -1),
            players=(
                AbsPlayer(cfg.starting_stack, 0, False, False),
                AbsPlayer(cfg.starting_stack, 0, False, False),
            ),
            history=(),
            to_act=CHANCE,
            done=False,
            street_histories=(),
        )

    def is_terminal(self, state: AbsState) -> bool:
        return state.done

    def utility(self, state: AbsState, player: int) -> float:
        if not state.done:
            raise ValueError("utility only at terminal states")
        # Stacks already reflect the final chip counts; utility is profit.
        start = self.config.starting_stack
        return float(state.players[player].stack - start)

    def current_player(self, state: AbsState) -> int:
        return state.to_act

    def legal_actions(self, state: AbsState) -> tuple[str, ...]:
        if state.done or state.to_act == CHANCE:
            return ()
        player = state.players[state.to_act]
        to_call = state.current_bet - player.street_bet
        can_raise = (
            state.raises < MAX_RAISES_PER_STREET
            and player.stack > to_call
            and any(
                (not p.folded) and (p.stack > 0) and i != state.to_act
                for i, p in enumerate(state.players)
            )
        )
        return abstract_actions(
            to_call=to_call, stack=player.stack, pot=state.pot, can_raise=can_raise
        )

    def next_state(self, state: AbsState, action: str) -> AbsState:
        if state.to_act == CHANCE:
            return self._apply_chance(state, action)
        return self._apply_player(state, action)

    def information_set(self, state: AbsState, player: int) -> str:
        # Buckets are cached on the state when cards are dealt — never recompute
        # equity inside the MCCFR hot path.
        prior = "|".join("/".join(h) for h in state.street_histories)
        current = "/".join(state.history)
        return f"p{player}|{state.street}|b{state.buckets[player]}|{prior}|{current}"

    def chance_outcomes(self, state: AbsState) -> tuple[tuple[str, float], ...]:
        # External-sampling MCCFR samples chance itself; the protocol method is
        # used by vanilla CFR. We expose a single sentinel — MCCFR deals cards
        # via ``sample_chance``.
        if state.to_act != CHANCE:
            return ()
        return (("sample", 1.0),)

    def sample_chance(self, state: AbsState, rng: random.Random) -> AbsState:
        """Deal hole cards or the next board street."""
        if state.holes:
            return self._deal_board(state, rng)
        return self._deal_holes(state, rng)

    # -------------------------------------------------------------- internals

    def _apply_chance(self, state: AbsState, action: str) -> AbsState:
        # Deterministic fallback for protocol completeness: use a fixed seed.
        return self.sample_chance(state, random.Random(hash(action) & 0xFFFFFFFF))

    def _deal_holes(self, state: AbsState, rng: random.Random) -> AbsState:
        cards = list(FULL_DECK)
        rng.shuffle(cards)
        holes = ((cards[0], cards[1]), (cards[2], cards[3]))
        buckets = (hand_bucket(holes[0]), hand_bucket(holes[1]))
        cfg = self.config
        # Heads-up: button posts SB and acts first preflop.
        sb, bb = state.button, 1 - state.button
        players = list(state.players)
        players[sb] = _post(players[sb], cfg.small_blind)
        players[bb] = _post(players[bb], cfg.big_blind)
        pot = cfg.small_blind + cfg.big_blind
        return replace(
            state,
            holes=holes,
            buckets=buckets,
            players=(players[0], players[1]),
            pot=pot,
            current_bet=cfg.big_blind,
            to_act=sb,
            history=(),
            raises=0,
        )

    def _deal_board(self, state: AbsState, rng: random.Random) -> AbsState:
        used = {c for hole in state.holes for c in hole} | set(state.board)
        remaining = [c for c in FULL_DECK if c not in used]
        draw = BOARD_CARDS[state.street] - len(state.board)
        new_board = state.board + tuple(rng.sample(remaining, draw))
        # Refresh buckets for the new board (still once per street, not per node).
        buckets = (
            hand_bucket(state.holes[0], new_board),
            hand_bucket(state.holes[1], new_board),
        )
        # First to act postflop is the big blind (non-button).
        first = 1 - state.button
        players = (
            replace(state.players[0], street_bet=0),
            replace(state.players[1], street_bet=0),
        )
        to_act = first if not players[first].folded and players[first].stack > 0 else state.button
        return replace(
            state,
            board=new_board,
            buckets=buckets,
            players=players,
            current_bet=0,
            raises=0,
            history=(),
            to_act=to_act,
            done=False,
        )

    def _apply_player(self, state: AbsState, action: str) -> AbsState:
        player_i = state.to_act
        player = state.players[player_i]
        to_call = state.current_bet - player.street_bet
        players = list(state.players)
        pot = state.pot
        current_bet = state.current_bet
        raises = state.raises
        history = (*state.history, f"{player_i}:{action}")

        if action == FOLD:
            players[player_i] = replace(player, folded=True)
            winner = 1 - player_i
            players[winner] = replace(players[winner], stack=players[winner].stack + pot)
            return replace(
                state,
                players=(players[0], players[1]),
                pot=0,
                history=history,
                done=True,
                to_act=CHANCE,
            )

        if action == CHECK_CALL:
            pay = min(to_call, player.stack)
            players[player_i] = _commit(player, pay)
            pot += pay
        else:
            raise_to = abstract_to_raise_to(
                action,
                street_bet=player.street_bet,
                to_call=to_call,
                stack=player.stack,
                pot=pot,
            )
            pay = raise_to - player.street_bet
            pay = min(pay, player.stack)
            players[player_i] = _commit(player, pay)
            pot += pay
            if raise_to > current_bet:
                raises += 1
                current_bet = players[player_i].street_bet

        state = replace(
            state,
            players=(players[0], players[1]),
            pot=pot,
            current_bet=current_bet,
            raises=raises,
            history=history,
        )
        return self._after_action(state)

    def _after_action(self, state: AbsState) -> AbsState:
        live = [i for i, p in enumerate(state.players) if not p.folded]
        if len(live) == 1:
            winner = live[0]
            players = list(state.players)
            players[winner] = replace(players[winner], stack=players[winner].stack + state.pot)
            return replace(state, players=(players[0], players[1]), pot=0, done=True, to_act=CHANCE)

        # Next actor who still needs to act.
        nxt = 1 - state.to_act
        if _needs_action(state, nxt):
            return replace(state, to_act=nxt)
        if _needs_action(state, state.to_act):
            return replace(state, to_act=state.to_act)

        # Betting round over.
        return self._end_street(state)

    def _end_street(self, state: AbsState) -> AbsState:
        # Return uncalled bet.
        bets = [p.street_bet for p in state.players]
        top, second = sorted(bets, reverse=True)[:2]
        players = list(state.players)
        pot = state.pot
        if top > second:
            for i, p in enumerate(players):
                if p.street_bet == top:
                    refund = top - second
                    players[i] = replace(p, stack=p.stack + refund, street_bet=second)
                    pot -= refund
                    break

        histories = (*state.street_histories, state.history)
        can_bet = sum(1 for p in players if not p.folded and p.stack > 0) >= 2
        cleared = replace(
            state,
            players=(players[0], players[1]),
            pot=pot,
            current_bet=0,
            raises=0,
            history=(),
            street_histories=histories,
        )
        if state.street == "river":
            return self._showdown(cleared)

        idx = STREETS.index(state.street) + 1
        advanced = replace(cleared, street=STREETS[idx], to_act=CHANCE)
        if not can_bet:
            # All-in runout: deal every remaining street with no more betting.
            rng = random.Random(sum(int(c) for hole in state.holes for c in hole) + pot)
            while True:
                advanced = self.sample_chance(advanced, rng)
                if advanced.street == "river" and len(advanced.board) == 5:
                    return self._showdown(advanced)
                nxt = STREETS.index(advanced.street) + 1
                advanced = replace(
                    advanced,
                    street=STREETS[nxt],
                    to_act=CHANCE,
                    players=(
                        replace(advanced.players[0], street_bet=0),
                        replace(advanced.players[1], street_bet=0),
                    ),
                    current_bet=0,
                    history=(),
                )
        return advanced

    def _showdown(self, state: AbsState) -> AbsState:
        board = state.board
        if len(board) < 5:
            # Should have been run out; deal remaining for safety.
            used = {c for hole in state.holes for c in hole} | set(board)
            remaining = [c for c in FULL_DECK if c not in used]
            board = board + tuple(remaining[: 5 - len(board)])
        live = [i for i, p in enumerate(state.players) if not p.folded]
        values = {i: evaluate((*state.holes[i], *board)) for i in live}
        best = max(values.values())
        winners = [i for i, v in values.items() if v == best]
        share, odd = divmod(state.pot, len(winners))
        players = list(state.players)
        for n, i in enumerate(winners):
            players[i] = replace(players[i], stack=players[i].stack + share + (1 if n < odd else 0))
        return replace(
            state,
            board=board,
            players=(players[0], players[1]),
            pot=0,
            done=True,
            to_act=CHANCE,
        )


def _post(player: AbsPlayer, amount: int) -> AbsPlayer:
    pay = min(amount, player.stack)
    return _commit(player, pay)


def _commit(player: AbsPlayer, amount: int) -> AbsPlayer:
    amount = min(amount, player.stack)
    stack = player.stack - amount
    return AbsPlayer(
        stack=stack,
        street_bet=player.street_bet + amount,
        folded=player.folded,
        all_in=stack == 0,
    )


def _needs_action(state: AbsState, seat: int) -> bool:
    player = state.players[seat]
    if player.folded or player.all_in or player.stack == 0:
        return False
    if player.street_bet < state.current_bet:
        return True
    # Has matched but not yet acted on this street (e.g. BB option).
    acted = any(h.startswith(f"{seat}:") for h in state.history)
    if acted:
        return False
    opp = state.players[1 - seat]
    return (not opp.folded) and (opp.stack > 0 or player.street_bet < state.current_bet)

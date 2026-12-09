"""Kuhn poker: the smallest non-trivial imperfect-information poker game.

Three cards (J, Q, K), two players, ante 1 each, bets of size 1. The game tree
has a handful of information sets, so vanilla CFR can solve it exactly. The
known Nash equilibrium family (parameterised by a in [0, 1/3]) is used as a
sanity check that the trainer converges.

Equilibrium (Wikipedia / Neller & Lanctot):
    P1 with J bets with probability a
    P1 with Q always checks; calls a bet with probability a + 1/3
    P1 with K bets with probability 3a
    P2 facing a bet: fold J, call Q with 1/3, always call K
    P2 facing a check: bet J with 1/3, always check Q, always bet K

Value to player 1 is -1/18. Several ``a`` values are equilibria; the unique
frequencies (P2 call Q = 1/3, P2 bet J = 1/3, ...) are what the tests assert.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import permutations

from backend.cfr.game import CHANCE

J, Q, K = 0, 1, 2
CARD_NAMES = ("J", "Q", "K")

CHECK = "check"
BET = "bet"
FOLD = "fold"
CALL = "call"


@dataclass(frozen=True, slots=True)
class KuhnState:
    cards: tuple[int, ...]  # (p0_card, p1_card); empty before the deal
    history: tuple[str, ...]
    pot: int
    to_call: int
    done: bool
    winner: int | None  # set on a fold; otherwise the higher card wins at showdown
    contrib: tuple[int, int]  # chips each player has put in


class KuhnPoker:
    """Two-player Kuhn poker as a :class:`~backend.cfr.game.Game`."""

    num_players = 2

    def initial_state(self) -> KuhnState:
        return KuhnState(
            cards=(), history=(), pot=2, to_call=0, done=False, winner=None, contrib=(1, 1)
        )

    def is_terminal(self, state: KuhnState) -> bool:
        return state.done

    def utility(self, state: KuhnState, player: int) -> float:
        if not state.done:
            raise ValueError("utility is only defined at terminal states")
        if state.winner is not None:
            win = state.winner
        else:
            win = 0 if state.cards[0] > state.cards[1] else 1
        loser = 1 - win
        return float(state.contrib[loser] if player == win else -state.contrib[player])

    def current_player(self, state: KuhnState) -> int:
        if not state.cards:
            return CHANCE
        return len(state.history) % 2

    def legal_actions(self, state: KuhnState) -> tuple[str, ...]:
        if state.done or not state.cards:
            return ()
        if state.to_call > 0:
            return (FOLD, CALL)
        return (CHECK, BET)

    def next_state(self, state: KuhnState, action: str) -> KuhnState:
        if not state.cards:
            c0, c1 = (int(x) for x in action.split(","))
            return KuhnState(
                cards=(c0, c1),
                history=(),
                pot=2,
                to_call=0,
                done=False,
                winner=None,
                contrib=(1, 1),
            )

        player = self.current_player(state)
        history = (*state.history, action)
        pot = state.pot
        to_call = state.to_call
        contrib = list(state.contrib)
        done = False
        winner: int | None = None

        if action == BET:
            pot += 1
            contrib[player] += 1
            to_call = 1
        elif action == CALL:
            pot += 1
            contrib[player] += 1
            to_call = 0
            done = True  # call always ends Kuhn
        elif action == FOLD:
            done = True
            winner = 1 - player
            to_call = 0
        elif action == CHECK and history == (CHECK, CHECK):
            # P1 check, P2 check -> showdown. P1 check, P2 bet continues.
            done = True

        return KuhnState(
            cards=state.cards,
            history=history,
            pot=pot,
            to_call=to_call,
            done=done,
            winner=winner,
            contrib=(contrib[0], contrib[1]),
        )

    def information_set(self, state: KuhnState, player: int) -> str:
        card = CARD_NAMES[state.cards[player]]
        return f"{card}|{''.join(state.history)}"

    def chance_outcomes(self, state: KuhnState) -> tuple[tuple[str, float], ...]:
        if state.cards:
            return ()
        deals = list(permutations(range(3), 2))
        p = 1.0 / len(deals)
        return tuple((f"{c0},{c1}", p) for c0, c1 in deals)


def nash_unique_targets() -> dict[str, dict[str, float]]:
    """Information sets whose equilibrium frequencies are unique (independent of a)."""
    return {
        f"{CARD_NAMES[J]}|{BET}": {FOLD: 1.0, CALL: 0.0},
        f"{CARD_NAMES[Q]}|{BET}": {FOLD: 2 / 3, CALL: 1 / 3},
        f"{CARD_NAMES[K]}|{BET}": {FOLD: 0.0, CALL: 1.0},
        f"{CARD_NAMES[J]}|{CHECK}": {CHECK: 2 / 3, BET: 1 / 3},
        f"{CARD_NAMES[Q]}|{CHECK}": {CHECK: 1.0, BET: 0.0},
        f"{CARD_NAMES[K]}|{CHECK}": {CHECK: 0.0, BET: 1.0},
    }


def expected_value_under_average(
    game: KuhnPoker,
    profile: dict[str, dict[str, float]] | dict[str, dict[object, float]],
    iterations: int = 50_000,
    seed: int = 0,
) -> float:
    """Monte Carlo EV for player 0 under the average strategy profile."""
    rng = random.Random(seed)
    total = 0.0
    for _ in range(iterations):
        state = game.initial_state()
        deals = game.chance_outcomes(state)
        state = game.next_state(state, deals[rng.randrange(len(deals))][0])
        while not game.is_terminal(state):
            player = game.current_player(state)
            info = game.information_set(state, player)
            actions = game.legal_actions(state)
            probs = [profile.get(info, {}).get(a, 1.0 / len(actions)) for a in actions]
            mass = sum(probs) or 1.0
            probs = [p / mass for p in probs]
            pick = rng.random()
            cumulative = 0.0
            chosen = actions[-1]
            for action, prob in zip(actions, probs, strict=True):
                cumulative += prob
                if pick <= cumulative:
                    chosen = action
                    break
            state = game.next_state(state, chosen)
        total += game.utility(state, 0)
    return total / iterations

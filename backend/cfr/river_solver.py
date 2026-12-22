"""Live river subgame re-solve (range-vs-range CFR+).

A trained *blueprint* strategy plays every river from a coarse lookup. A real
solver does better: at the moment of decision it freezes the public state
(board, pot, stacks, both players' ranges) and solves the remaining betting
game from scratch. This module does exactly that for the river, in the spirit
of endgame solving in Libratus / DeepStack:

1. Rank every unblocked combo on the final board and collapse the ranking into
   ``K`` equal-mass *strength buckets* (the river has no draws, so strength is
   one-dimensional and bucketing loses little).
2. Build the betting tree from the current spot with a small abstraction
   (check/call/fold, ½-pot, pot, all-in; at most two raises).
3. Run **CFR+** (regret floor at zero, linear average weighting) in *vector
   form*: each traversal carries a reach vector over the ``K`` buckets, and
   showdown payoffs use prefix sums, so a terminal costs ``O(K)``.
4. Measure **exploitability** exactly with a best-response pass: how much a
   perfect opponent could win from the averaged strategy, as a % of the pot.

Everything is deterministic given the inputs; there is no randomness.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field

from backend.engine.cards import Card
from backend.engine.evaluator import evaluate
from backend.engine.ranges import COMBOS, NUM_COMBOS

MAX_RAISES = 2
BET_FRACTIONS = (0.5, 1.0)
_DEC, _FOLD, _SHOW = 0, 1, 2


@dataclass(frozen=True, slots=True)
class RiverSpot:
    """The public river state, from the acting player's ("hero") point of view."""

    pot: int  # chips in the middle now, including this street's bets
    hero_bet: int  # hero's wager on this street so far
    villain_bet: int
    hero_stack: int  # chips behind
    villain_stack: int
    big_blind: int
    villain_checked: bool = False  # villain already checked (hero can check back)
    raises_so_far: int = 0


@dataclass(slots=True)
class RiverSolution:
    actions: list[tuple[str, int]]  # root actions as (label, raise_to chips)
    strategy: list[list[float]]  # [bucket][action] probability at the root
    bucket_of_combo: list[int]  # per-combo bucket (-1 = blocked)
    buckets: int
    iterations: int
    exploit_pct: float  # exploitability as a % of the pot
    elapsed_ms: float
    hero_mass: list[float]  # range mass per bucket
    villain_mass: list[float]
    trace: list[tuple[int, float]] = field(default_factory=list)  # (iteration, exploit %)

    def probs_for(self, combo: int) -> list[float]:
        bucket = self.bucket_of_combo[combo]
        if bucket < 0:
            raise ValueError("combo is blocked by the board")
        return self.strategy[bucket]


class _Node:
    __slots__ = (
        "c",
        "children",
        "folder",
        "kind",
        "labels",
        "player",
        "pot_end",
        "raise_to",
        "regret",
        "ssum",
    )  # fmt: skip

    def __init__(self, kind: int) -> None:
        self.kind = kind
        self.player = 0
        self.labels: list[str] = []
        self.raise_to: list[int] = []
        self.children: list[_Node] = []
        self.c = (0, 0)
        self.pot_end = 0
        self.folder = -1
        self.regret: list[list[float]] = []
        self.ssum: list[list[float]] = []


def _build_tree(spot: RiverSpot, eff: int) -> tuple[_Node, list[_Node]]:
    decisions: list[_Node] = []
    pot_root = spot.pot

    def terminal(kind: int, c: tuple[int, int], folder: int = -1) -> _Node:
        node = _Node(kind)
        node.c = c
        node.pot_end = pot_root + c[0] + c[1]
        node.folder = folder
        return node

    def rec(
        p: int,
        bets: tuple[int, int],
        stacks: tuple[int, int],
        c: tuple[int, int],
        raises: int,
        checks: int,
    ) -> _Node:
        o = 1 - p
        node = _Node(_DEC)
        node.player = p
        decisions.append(node)
        top = max(bets)
        to_call = min(top - bets[p], stacks[p])

        if to_call > 0:
            node.labels.append("fold")
            node.raise_to.append(0)
            node.children.append(terminal(_FOLD, c, folder=p))
            paid = (c[0] + to_call, c[1]) if p == 0 else (c[0], c[1] + to_call)
            node.labels.append("call")
            node.raise_to.append(0)
            node.children.append(terminal(_SHOW, paid))
        else:
            node.labels.append("check")
            node.raise_to.append(0)
            if checks >= 1:
                node.children.append(terminal(_SHOW, c))
            else:
                node.children.append(rec(o, bets, stacks, c, raises, 1))

        if raises < MAX_RAISES and stacks[p] > to_call and stacks[o] > 0:
            pot_now = pot_root + c[0] + c[1]
            after_call = pot_now + to_call
            cap = bets[p] + stacks[p]
            min_inc = max(top - bets[p], spot.big_blind)
            options: dict[int, str] = {}
            for frac, name in zip(BET_FRACTIONS, ("half_pot", "pot"), strict=True):
                target = top + max(round(frac * after_call), min_inc)
                if target < cap:
                    options.setdefault(target, name)
            if cap > top:
                options[cap] = "all_in"
            for target in sorted(options):
                pay = target - bets[p]
                new_bets = (target, bets[1]) if p == 0 else (bets[0], target)
                new_stacks = (
                    (stacks[0] - pay, stacks[1]) if p == 0 else (stacks[0], stacks[1] - pay)
                )
                new_c = (c[0] + pay, c[1]) if p == 0 else (c[0], c[1] + pay)
                node.labels.append(options[target])
                node.raise_to.append(target)
                node.children.append(rec(o, new_bets, new_stacks, new_c, raises + 1, 0))
        return node

    checks = 1 if spot.villain_checked and spot.hero_bet == spot.villain_bet else 0
    root = rec(
        0,
        (spot.hero_bet, spot.villain_bet),
        (eff, eff),
        (0, 0),
        min(spot.raises_so_far, MAX_RAISES),
        checks,
    )
    return root, decisions


def bucketize(
    board: Sequence[Card],
    hero_w: Sequence[float],
    villain_w: Sequence[float],
    buckets: int,
) -> tuple[list[int], list[float], list[float]]:
    """Assign each unblocked combo a strength bucket of ~equal range mass."""
    dead = {int(c) for c in board}
    live = [i for i, (a, b) in enumerate(COMBOS) if int(a) not in dead and int(b) not in dead]
    values = {i: evaluate((*COMBOS[i], *board)) for i in live}
    live.sort(key=values.__getitem__)

    mass = [0.5 * (hero_w[i] + villain_w[i]) + 1e-9 for i in live]
    total = sum(mass)
    bucket_of = [-1] * NUM_COMBOS
    cum = 0.0
    pos = 0
    while pos < len(live):
        end = pos
        group_mass = 0.0
        while end < len(live) and values[live[end]] == values[live[pos]]:
            group_mass += mass[end]
            end += 1
        mid = (cum + group_mass / 2) / total
        bucket = min(buckets - 1, int(mid * buckets))
        for j in range(pos, end):
            bucket_of[live[j]] = bucket
        cum += group_mass
        pos = end

    hero_mass = [0.0] * buckets
    villain_mass = [0.0] * buckets
    for i in live:
        hero_mass[bucket_of[i]] += hero_w[i]
        villain_mass[bucket_of[i]] += villain_w[i]
    return bucket_of, _normalised(hero_mass), _normalised(villain_mass)


def _normalised(vec: list[float]) -> list[float]:
    total = sum(vec)
    if total <= 0:
        return [1.0 / len(vec)] * len(vec)
    return [x / total for x in vec]


def solve_river(
    board: Sequence[Card],
    hero_range: Sequence[float],
    villain_range: Sequence[float],
    spot: RiverSpot,
    *,
    buckets: int = 12,
    iterations: int = 250,
    time_budget_s: float | None = None,
    trace_at: Sequence[int] = (),
) -> RiverSolution:
    """Solve the river subgame and return the hero's root strategy by bucket.

    ``trace_at`` lists iteration counts at which to also measure exploitability
    (for convergence plots); each measurement costs one best-response pass.
    """
    if len(board) != 5:
        raise ValueError("river solve needs a five-card board")
    started = time.perf_counter()
    bucket_of, hero_mass, villain_mass = bucketize(board, hero_range, villain_range, buckets)
    k = buckets
    eff = max(0, min(spot.hero_stack, spot.villain_stack))
    root, decisions = _build_tree(spot, eff)
    for node in decisions:
        a = len(node.children)
        node.regret = [[0.0] * a for _ in range(k)]
        node.ssum = [[0.0] * a for _ in range(k)]
    masses = (hero_mass, villain_mass)

    def terminal_value(node: _Node, p: int, opp: list[float]) -> list[float]:
        total = sum(opp)
        c_p = node.c[p]
        if node.kind == _FOLD:
            if node.folder == p:
                return [-c_p * total] * k
            return [(node.pot_end - c_p) * total] * k
        out = [0.0] * k
        below = 0.0
        pe = node.pot_end
        for i in range(k):
            tie = opp[i]
            out[i] = pe * (below + 0.5 * tie) - c_p * total
            below += tie
        return out

    def strategy_now(node: _Node) -> list[list[float]]:
        sigma: list[list[float]] = []
        for row in node.regret:
            pos = [r if r > 0 else 0.0 for r in row]
            s = sum(pos)
            if s > 0:
                sigma.append([x / s for x in pos])
            else:
                sigma.append([1.0 / len(row)] * len(row))
        return sigma

    def cfr(node: _Node, p: int, own: list[float], opp: list[float], t: int) -> list[float]:
        if node.kind != _DEC:
            return terminal_value(node, p, opp)
        n_act = len(node.children)
        sigma = strategy_now(node)
        if node.player == p:
            vals = []
            for a, child in enumerate(node.children):
                own_a = [own[i] * sigma[i][a] for i in range(k)]
                vals.append(cfr(child, p, own_a, opp, t))
            out = [0.0] * k
            for i in range(k):
                s = 0.0
                for a in range(n_act):
                    s += sigma[i][a] * vals[a][i]
                out[i] = s
                reg = node.regret[i]
                ss = node.ssum[i]
                w = t * own[i]
                for a in range(n_act):
                    nr = reg[a] + vals[a][i] - s
                    reg[a] = nr if nr > 0 else 0.0
                    ss[a] += w * sigma[i][a]
            return out
        out = [0.0] * k
        for a, child in enumerate(node.children):
            opp_a = [opp[i] * sigma[i][a] for i in range(k)]
            v = cfr(child, p, own, opp_a, t)
            for i in range(k):
                out[i] += v[i]
        return out

    done = 0
    checkpoints = set(trace_at)
    trace: list[tuple[int, float]] = []
    for t in range(1, iterations + 1):
        for p in (0, 1):
            cfr(root, p, list(masses[p]), list(masses[1 - p]), t)
        done = t
        if t in checkpoints:
            snap = _exploitability(root, masses, k, _average(root, k), spot.pot)
            trace.append((t, 100.0 * snap / max(spot.pot, 1)))
        if time_budget_s is not None and t >= 40 and time.perf_counter() - started > time_budget_s:
            break

    avg = _average(root, k)
    expl = _exploitability(root, masses, k, avg, spot.pot)
    return RiverSolution(
        actions=list(zip(root.labels, root.raise_to, strict=True)),
        strategy=[avg[id(root)][i] for i in range(k)],
        bucket_of_combo=bucket_of,
        buckets=k,
        iterations=done,
        exploit_pct=100.0 * expl / max(spot.pot, 1),
        elapsed_ms=(time.perf_counter() - started) * 1000.0,
        hero_mass=hero_mass,
        villain_mass=villain_mass,
        trace=trace,
    )


def _average(root: _Node, k: int) -> dict[int, list[list[float]]]:
    """Normalised average strategy for every decision node, keyed by ``id(node)``."""
    out: dict[int, list[list[float]]] = {}

    def walk(node: _Node) -> None:
        if node.kind != _DEC or id(node) in out:
            return
        rows = []
        for ss in node.ssum:
            total = sum(ss)
            rows.append([x / total for x in ss] if total > 0 else [1.0 / len(ss)] * len(ss))
        out[id(node)] = rows
        for child in node.children:
            walk(child)

    walk(root)
    return out


def _exploitability(
    root: _Node,
    masses: tuple[list[float], list[float]],
    k: int,
    avg: dict[int, list[list[float]]],
    pot_root: int,
) -> float:
    """Exact best-response gap of the averaged strategy, in chips (zero-sum)."""

    def terminal_value(node: _Node, p: int, opp: list[float]) -> list[float]:
        total = sum(opp)
        c_p = node.c[p]
        if node.kind == _FOLD:
            if node.folder == p:
                return [-c_p * total] * k
            return [(node.pot_end - c_p) * total] * k
        out = [0.0] * k
        below = 0.0
        for i in range(k):
            out[i] = node.pot_end * (below + 0.5 * opp[i]) - c_p * total
            below += opp[i]
        return out

    def br(node: _Node, p: int, opp: list[float]) -> list[float]:
        if node.kind != _DEC:
            return terminal_value(node, p, opp)
        if node.player == p:
            best = [-1e18] * k
            for child in node.children:
                v = br(child, p, opp)
                for i in range(k):
                    if v[i] > best[i]:
                        best[i] = v[i]
            return best
        rows = avg[id(node)]
        out = [0.0] * k
        for a, child in enumerate(node.children):
            opp_a = [opp[i] * rows[i][a] for i in range(k)]
            v = br(child, p, opp_a)
            for i in range(k):
                out[i] += v[i]
        return out

    total = 0.0
    for p in (0, 1):
        values = br(root, p, list(masses[1 - p]))
        total += sum(masses[p][i] * values[i] for i in range(k))
    return max(0.0, (total - pot_root) / 2.0)

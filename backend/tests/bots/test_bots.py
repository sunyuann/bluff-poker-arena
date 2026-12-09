import random

import pytest

from backend.bots.base import Bot, Decision
from backend.bots.monte_carlo_bot import MonteCarloBot
from backend.bots.personality import PersonalityBot
from backend.bots.random_bot import RandomBot
from backend.bots.registry import create_bot
from backend.bots.rule_bot import RuleBot
from backend.bots.strength import MadeHand, chen_score, read_postflop
from backend.engine.actions import ActionType
from backend.engine.cards import parse_cards
from backend.engine.observation import PlayerObservation
from backend.engine.state import GameState
from backend.tests.helpers import play, start

_ALWAYS_LEGAL = (RandomBot, RuleBot, MonteCarloBot, PersonalityBot)


@pytest.mark.parametrize(
    ("hole", "score"),
    [("As Ad", 20), ("Kc Kd", 16), ("2c 2d", 5), ("As Ks", 12), ("Js Ts", 9), ("7c 2d", -1)],
)
def test_chen_score(hole: str, score: int) -> None:
    assert chen_score(parse_cards(hole)) == score


@pytest.mark.parametrize(
    ("hole", "board", "bucket"),
    [
        ("As Kd", "Ah 7c 2d", MadeHand.TOP_PAIR),
        ("Qs Qd", "Jh 7c 2d", MadeHand.TOP_PAIR),  # overpair
        ("7s 6d", "Ah 7c 2d", MadeHand.WEAK_PAIR),
        ("As 7d", "Ah 7c 2d", MadeHand.STRONG),  # two pair
        ("2s 2d", "Ah 7c 2c", MadeHand.STRONG),  # set
        ("Ks Qd", "Ah 7c 7d", MadeHand.NOTHING),  # the board's pair isn't ours
        ("2s 3d", "Ah Ac 7d 7h", MadeHand.NOTHING),  # board two pair
        ("9s 8s", "Ts Js Qd", MadeHand.STRONG),  # straight
    ],
)
def test_read_postflop(hole: str, board: str, bucket: MadeHand) -> None:
    assert read_postflop(parse_cards(hole), parse_cards(board)).bucket == bucket


def observe_first_decision(holes: list[str], board: str = "", *script: str) -> PlayerObservation:
    state, _ = start([10_000] * len(holes), holes=holes, board=board, button=0)
    play(state, *script)
    assert state.to_act is not None
    return state.observation_for(state.to_act)


def test_rule_bot_raises_premium_hands_preflop() -> None:
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"])
    decision = RuleBot().decide(obs)
    assert decision.action is ActionType.RAISE
    assert decision.amount == 300
    assert "Chen 20" in decision.reasoning


def test_rule_bot_folds_trash_to_a_raise() -> None:
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"], "", "0: raise 300")
    assert RuleBot().decide(obs).action is ActionType.FOLD


def test_rule_bot_value_bets_strong_hands_postflop() -> None:
    obs = observe_first_decision(
        ["Kc Qd", "Ah 7d", "9h 3s"], "As 7c 2d 5h 9c", "0: call", "1: call", "2: check"
    )
    assert obs.seat == 1  # the small blind acts first after the flop
    decision = RuleBot().decide(obs)
    assert decision.action is ActionType.BET
    assert "Two Pair" in decision.reasoning


def test_rule_bot_never_folds_when_check_is_free() -> None:
    obs = observe_first_decision(["7c 2d", "8h 3s", "4c 9d"], "", "0: call", "1: call")
    assert obs.legal.can_check
    assert RuleBot().decide(obs).action is ActionType.CHECK


def play_random_hands(bots: list[Bot], hands: int, seed: int) -> None:
    """Play hands, asserting every decision is either legal or correctable."""
    rng = random.Random(seed)
    for _ in range(hands):
        state, _ = GameState.start(
            names=[b.name for b in bots],
            stacks=[rng.randint(50, 5000) for _ in bots],
            button=0,
            small_blind=50,
            big_blind=100,
            seed=rng.getrandbits(32),
        )
        while not state.is_complete:
            assert state.to_act is not None
            obs = state.observation_for(state.to_act)
            decision = bots[state.to_act].decide(obs)
            action, note = obs.legal.correct(decision.action, decision.amount)
            assert decision.reasoning
            if isinstance(bots[state.to_act], _ALWAYS_LEGAL):
                assert note is None, f"{bots[state.to_act]} chose an illegal {decision}"
            state.apply_action(action)


def test_builtin_bots_only_choose_legal_actions() -> None:
    bots: list[Bot] = [RandomBot("R1", seed=1), RuleBot("Rule"), RandomBot("R2", seed=2)]
    play_random_hands(bots, hands=500, seed=3)


def test_random_bot_is_reproducible() -> None:
    obs = observe_first_decision(["As Ad", "7c 2d", "8h 3s"])
    bot_a, bot_b = RandomBot(seed=9), RandomBot(seed=9)
    assert [bot_a.decide(obs) for _ in range(20)] == [bot_b.decide(obs) for _ in range(20)]


def test_registry() -> None:
    assert isinstance(create_bot("rule", "X"), RuleBot)
    assert isinstance(create_bot("random", "Y", seed=4), RandomBot)
    with pytest.raises(ValueError, match="unknown bot type"):
        create_bot("nope", "Z")


def test_decision_defaults() -> None:
    d = Decision(ActionType.CHECK)
    assert (d.amount, d.reasoning, d.table_talk) == (0, "", None)

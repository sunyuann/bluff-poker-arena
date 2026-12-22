"""Opponent modelling and exploitation: learning, reweighting, and wiring."""

from __future__ import annotations

import pytest

from backend.arena.benchmark import duplicate_match
from backend.bots.exploit import exploit, exploit_weights
from backend.bots.opponent_model import (
    BASE_FOLD,
    FULL_CONFIDENCE,
    NEUTRAL,
    OpponentModel,
    Profile,
)
from backend.bots.registry import VARIANT_TYPES, create_bot
from backend.cfr.abstraction import ALL_IN, CHECK_CALL, FOLD, HALF_POT, POT
from backend.engine.actions import ActionType
from backend.engine.events import Event, HandStarted, PlayerActed, StreetDealt
from backend.engine.observation import Street
from backend.engine.ranges import ActionStyle, action_likelihood

ACTIONS = (FOLD, CHECK_CALL, HALF_POT, POT, ALL_IN)
FLAT = [0.2] * 5


def _hand_start() -> Event:
    return HandStarted(
        hand_number=1,
        seed=None,
        button=0,
        small_blind_seat=0,
        big_blind_seat=1,
        small_blind=1,
        big_blind=2,
        names=("a", "b"),
        stacks=(200, 200),
        dealt_in=(0, 1),
    )


def _act(seat: int, action: ActionType, street: Street = Street.FLOP) -> Event:
    return PlayerActed(
        seat=seat, street=street, action=action, added=0, street_total=0, all_in=False, pot=0
    )


def _flop() -> Event:
    return StreetDealt(street=Street.FLOP, cards=(), board=())


def _play_hands(model: OpponentModel, hands: int, response: ActionType) -> None:
    """Seat 0 bets the flop every hand; seat 1 always answers with ``response``."""
    for _ in range(hands):
        model.observe(_hand_start())
        model.observe(_flop())
        model.observe(_act(0, ActionType.BET))
        model.observe(_act(1, response))


def _profile(fold: float, aggr: float, confidence: float = 1.0) -> Profile:
    spots = int(confidence * FULL_CONFIDENCE)
    return Profile(fold, fold, aggr, aggr, spots, spots)


# --------------------------------------------------------------- the model


def test_unknown_opponent_looks_typical() -> None:
    profile = OpponentModel().profile(1)
    assert profile == NEUTRAL
    assert profile.confidence == 0


def test_model_learns_a_folder_and_a_caller() -> None:
    folder, caller = OpponentModel(), OpponentModel()
    _play_hands(folder, 40, ActionType.FOLD)
    _play_hands(caller, 40, ActionType.CALL)
    assert folder.profile(1).fold_post > 0.8
    assert caller.profile(1).fold_post < 0.15
    # The bettor is never facing a bet in these hands, so nothing is learned
    # about how they fold.
    assert folder.profile(0).fold_post == pytest.approx(BASE_FOLD["post"])


def test_model_learns_aggression() -> None:
    model = OpponentModel()
    for _ in range(40):
        model.observe(_hand_start())
        model.observe(_flop())
        model.observe(_act(1, ActionType.BET))
        model.observe(_act(0, ActionType.FOLD))
    assert model.profile(1).aggr_post > 0.8


def test_checking_and_calling_are_not_aggression() -> None:
    model = OpponentModel()
    for _ in range(40):
        model.observe(_hand_start())
        model.observe(_flop())
        model.observe(_act(1, ActionType.CHECK))
        model.observe(_act(0, ActionType.CHECK))
    assert model.profile(1).aggr_post < 0.15


def test_little_evidence_moves_the_estimate_only_a_little() -> None:
    model = OpponentModel()
    _play_hands(model, 2, ActionType.FOLD)
    profile = model.profile(1)
    assert BASE_FOLD["post"] < profile.fold_post < 0.55
    assert profile.confidence < 0.2


def test_street_resets_who_is_the_aggressor() -> None:
    model = OpponentModel()
    model.observe(_hand_start())
    model.observe(_flop())
    model.observe(_act(0, ActionType.BET))
    model.observe(_act(1, ActionType.CALL))
    model.observe(StreetDealt(street=Street.TURN, cards=(), board=()))
    model.observe(_act(1, ActionType.CHECK, Street.TURN))
    profile = model.profile(1)
    # One spot facing a bet (the call), one with a chance to bet (the check).
    assert (profile.faced, profile.opened) == (1, 1)


# ------------------------------------------------------------ exploitation


def _weights(profile: Profile, strength: float, street: Street = Street.FLOP) -> dict[str, float]:
    w = exploit_weights(
        ACTIONS, profile, street=street, strength=strength, stack=150, pot_after_call=40
    )
    return dict(zip(ACTIONS, w, strict=True))


def test_no_evidence_changes_nothing() -> None:
    assert (
        exploit_weights(
            ACTIONS, NEUTRAL, street=Street.FLOP, strength=0.1, stack=150, pot_after_call=40
        )
        == [1.0] * 5
    )
    assert exploit(
        ACTIONS, FLAT, NEUTRAL, street=Street.FLOP, strength=0.1, stack=150, pot_after_call=40
    ) == pytest.approx(FLAT)


def test_bluffs_go_up_against_a_folder_and_down_against_a_caller() -> None:
    nit = _weights(_profile(fold=0.85, aggr=0.3), strength=0.1)
    station = _weights(_profile(fold=0.10, aggr=0.3), strength=0.1)
    assert nit[POT] > 1.5 > 1.0 > station[POT]
    assert nit[HALF_POT] > 1.0 > station[HALF_POT]


def test_value_bets_go_up_against_a_caller() -> None:
    station = _weights(_profile(fold=0.10, aggr=0.3), strength=0.95)
    nit = _weights(_profile(fold=0.85, aggr=0.3), strength=0.95)
    assert station[POT] > 1.0 > nit[POT]


def test_middling_hands_are_left_alone() -> None:
    mid = _weights(_profile(fold=0.9, aggr=0.35), strength=0.52)
    assert mid[HALF_POT] == mid[POT] == pytest.approx(1.0)


def test_folding_to_a_maniac_is_discouraged() -> None:
    maniac = _weights(_profile(fold=0.4, aggr=0.9), strength=0.5)
    passive = _weights(_profile(fold=0.4, aggr=0.05), strength=0.5)
    assert maniac[FOLD] < 1.0 < passive[FOLD]


def test_confidence_scales_the_adjustment() -> None:
    sure = _weights(_profile(0.9, 0.3, confidence=1.0), strength=0.1)[POT]
    unsure = _weights(_profile(0.9, 0.3, confidence=0.3), strength=0.1)[POT]
    assert 1.0 < unsure < sure


def test_exploit_returns_a_distribution_and_keeps_the_ranking_sane() -> None:
    probs = exploit(
        ACTIONS,
        [0.1, 0.4, 0.1, 0.3, 0.1],
        _profile(0.9, 0.3),
        street=Street.FLOP,
        strength=0.1,
        stack=150,
        pot_after_call=40,
    )
    assert sum(probs) == pytest.approx(1.0)
    assert all(p >= 0 for p in probs)
    assert probs[ACTIONS.index(POT)] > 0.3  # shifted toward the bluff, not rebuilt around it


# --------------------------------------------------------------- the wiring


def test_neutral_style_leaves_the_range_model_unchanged() -> None:
    for strength in (0.05, 0.4, 0.9):
        for kind in ("fold", "passive", "aggr"):
            plain = action_likelihood(strength, kind, to_call=20, pot_before=60, size=0.66)
            styled = action_likelihood(
                strength, kind, to_call=20, pot_before=60, size=0.66, style=ActionStyle()
            )
            assert styled == pytest.approx(plain)


def test_a_loose_bettor_is_read_as_having_weaker_hands() -> None:
    maniac = ActionStyle(bluff_scale=3.0, bet_shift=-0.2)
    weak = 0.35
    plain = action_likelihood(weak, "aggr", to_call=0, pot_before=60, size=0.66)
    loose = action_likelihood(weak, "aggr", to_call=0, pot_before=60, size=0.66, style=maniac)
    assert loose > plain


def test_adaptive_flag_selects_the_variant() -> None:
    assert create_bot("professor", "a").adaptive is True  # type: ignore[attr-defined]
    assert "professor_static" in VARIANT_TYPES
    assert create_bot("professor_static", "b").adaptive is False  # type: ignore[attr-defined]


def test_adaptive_fox_plays_a_full_match() -> None:
    result = duplicate_match("professor", "professor_static", deals=3, seed=5)
    assert result.deals == 3

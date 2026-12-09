"""Sanity check: vanilla CFR on Kuhn poker converges to the known Nash."""

from __future__ import annotations

import pytest

from backend.cfr.kuhn import (
    BET,
    CALL,
    CHECK,
    FOLD,
    KuhnPoker,
    expected_value_under_average,
    nash_unique_targets,
)
from backend.cfr.trainer import CFRTrainer, strategy_l1_distance


@pytest.mark.slow
def test_kuhn_cfr_converges_to_nash() -> None:
    game = KuhnPoker()
    trainer = CFRTrainer(game)
    store = trainer.train(20_000, initial_state=game.initial_state())
    profile = store.average_profile()
    targets = nash_unique_targets()

    # Average L1 distance to the unique Nash frequencies should be small.
    assert strategy_l1_distance(profile, targets) < 0.08

    # Spot-check the classic 1/3 frequencies.
    assert profile[f"Q|{BET}"][CALL] == pytest.approx(1 / 3, abs=0.05)
    assert profile[f"J|{CHECK}"][BET] == pytest.approx(1 / 3, abs=0.05)
    assert profile[f"K|{CHECK}"][BET] == pytest.approx(1.0, abs=0.05)
    assert profile[f"J|{BET}"][FOLD] == pytest.approx(1.0, abs=0.05)

    # Game value for player 1 is -1/18 ≈ -0.0556.
    ev = expected_value_under_average(game, profile, iterations=40_000, seed=1)
    assert ev == pytest.approx(-1 / 18, abs=0.02)


def test_kuhn_cfr_improves_quickly() -> None:
    """A short run should already move toward the known P2 frequencies."""
    game = KuhnPoker()
    trainer = CFRTrainer(game)
    store = trainer.train(2_000, initial_state=game.initial_state())
    profile = store.average_profile()
    assert strategy_l1_distance(profile, nash_unique_targets()) < 0.25
    # P1 with K should mostly bet as training progresses (3a with a up to 1/3).
    assert profile["K|"][BET] > 0.4
    assert profile["Q|"][CHECK] > 0.8

from backend.engine.pots import Pot, compute_pots


def test_single_pot_when_everyone_contributes_equally() -> None:
    assert compute_pots({0: 100, 1: 100, 2: 100}, {0, 1, 2}) == [Pot(300, (0, 1, 2))]


def test_layered_side_pots() -> None:
    # Example from the module docstring: D folded after putting in 50.
    contributions = {0: 100, 1: 250, 2: 400, 3: 50}
    assert compute_pots(contributions, {0, 1, 2}) == [
        Pot(350, (0, 1, 2)),
        Pot(300, (1, 2)),
        Pot(150, (2,)),
    ]


def test_folded_chips_are_merged_into_pots_without_creating_layers() -> None:
    # Two folded players at different levels below the live players.
    contributions = {0: 500, 1: 500, 2: 100, 3: 300}
    assert compute_pots(contributions, {0, 1}) == [Pot(1400, (0, 1))]


def test_four_different_all_in_levels() -> None:
    contributions = {0: 100, 1: 200, 2: 300, 3: 300}
    assert compute_pots(contributions, {0, 1, 2, 3}) == [
        Pot(400, (0, 1, 2, 3)),
        Pot(300, (1, 2, 3)),
        Pot(200, (2, 3)),
    ]


def test_layer_above_all_live_players_is_not_lost() -> None:
    # Cannot happen once uncalled bets are returned, but chips must never vanish.
    pots = compute_pots({0: 100, 1: 300}, {0})
    assert sum(p.amount for p in pots) == 400
    assert pots == [Pot(400, (0,))]


def test_zero_contributions_are_ignored() -> None:
    assert compute_pots({0: 0, 1: 50, 2: 50}, {1, 2}) == [Pot(100, (1, 2))]

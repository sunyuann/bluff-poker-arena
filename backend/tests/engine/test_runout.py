import pytest

from backend.engine.cards import parse_cards
from backend.engine.runout import known_hand_equities


def test_aces_crush_seven_deuce_preflop() -> None:
    shares, samples, exact = known_hand_equities(
        [parse_cards("As Ad"), parse_cards("7h 2c")],
        iterations=4_000,
        seed=1,
    )
    assert not exact
    assert samples == 4_000
    assert shares[0] == pytest.approx(0.85, abs=0.03)
    assert shares[0] + shares[1] == pytest.approx(1.0)


def test_flop_enumeration_is_exact_and_sums_to_one() -> None:
    shares, samples, exact = known_hand_equities(
        [parse_cards("Ah Kh"), parse_cards("7c 2d")],
        parse_cards("Qh Jh 2s"),
    )
    assert exact
    assert samples > 100
    assert sum(shares) == pytest.approx(1.0)
    assert shares[0] > shares[1]


def test_river_nut_flush_is_certain() -> None:
    shares, samples, exact = known_hand_equities(
        [parse_cards("Ah 9h"), parse_cards("Kc Qd")],
        parse_cards("Kh 4h 2h 7c 3h"),
    )
    assert exact
    assert samples == 1
    assert shares[0] == 1.0
    assert shares[1] == 0.0


def test_chop_on_board_royal() -> None:
    shares, _, exact = known_hand_equities(
        [parse_cards("2c 3d"), parse_cards("4h 5s"), parse_cards("7d 8c")],
        parse_cards("As Ks Qs Js Ts"),
    )
    assert exact
    assert shares == pytest.approx((1 / 3, 1 / 3, 1 / 3))

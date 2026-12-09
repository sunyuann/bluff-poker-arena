import pytest

from backend.bots.equity import estimate_equity, exact_equity_heads_up
from backend.engine.cards import parse_cards


def test_aces_vs_random_hand_matches_known_preflop_equity() -> None:
    # Pocket aces against one random hand are about 85.2% preflop (standard table).
    estimate = estimate_equity(parse_cards("As Ad"), opponents=1, iterations=60_000, seed=1)
    assert estimate.equity == pytest.approx(0.852, abs=0.01)


@pytest.mark.parametrize(
    ("hole", "board"),
    [
        ("Ah Kd", "Qc Jh 2s 7d 9c"),  # river: no runouts, only opponent hands are sampled
        ("7c 6d", "7h 2s 9c Kd"),  # turn: one card to come
        ("Qs Js", "Ts 9h 4d Kc"),  # turn: a draw that may or may not complete
    ],
)
def test_monte_carlo_agrees_with_exact_enumeration(hole: str, board: str) -> None:
    exact = exact_equity_heads_up(parse_cards(hole), parse_cards(board))
    estimate = estimate_equity(
        parse_cards(hole), parse_cards(board), opponents=1, iterations=30_000, seed=7
    )
    # Four standard errors is a generous bound that still fails on a real bias.
    assert abs(estimate.equity - exact) <= 4 * estimate.std_error + 1e-9


def test_exact_river_equity_of_a_dominating_hand() -> None:
    # A made flush against a board with no flush or straight draw wins only on
    # the opponent's cards, so the exact value is well above 0.9.
    assert exact_equity_heads_up(parse_cards("Ah 9h"), parse_cards("Kh 4h 2h 7c Qd")) > 0.9


def test_certain_win_has_equity_one_and_no_error() -> None:
    # Ah Kh with Qh Jh Th is a royal flush. No two-card hand can match it.
    estimate = estimate_equity(
        parse_cards("Ah Kh"), parse_cards("Qh Jh Th 2c 3d"), opponents=3, iterations=500, seed=0
    )
    assert estimate.equity == 1.0
    assert estimate.std_error == 0.0


@pytest.mark.parametrize("opponents", [1, 2, 3])
def test_board_playing_for_everyone_splits_pot_evenly(opponents: int) -> None:
    # The board is a royal flush, so every hand plays the board and ties.
    estimate = estimate_equity(
        parse_cards("2c 3d"),
        parse_cards("As Ks Qs Js Ts"),
        opponents=opponents,
        iterations=200,
        seed=3,
    )
    assert estimate.equity == pytest.approx(1 / (opponents + 1))
    assert estimate.std_error == 0.0


def test_same_seed_gives_same_estimate() -> None:
    hole, board = parse_cards("Ac Kc"), parse_cards("Qc 7d 2s")
    a = estimate_equity(hole, board, opponents=2, iterations=2_000, seed=42)
    b = estimate_equity(hole, board, opponents=2, iterations=2_000, seed=42)
    c = estimate_equity(hole, board, opponents=2, iterations=2_000, seed=43)
    assert a == b
    assert a != c


def test_more_opponents_means_less_equity() -> None:
    hole = parse_cards("Kc Qc")
    heads_up = estimate_equity(hole, opponents=1, iterations=20_000, seed=5).equity
    crowded = estimate_equity(hole, opponents=5, iterations=20_000, seed=5).equity
    assert heads_up > crowded + 0.15


@pytest.mark.parametrize(
    ("hole", "board", "opponents", "message"),
    [
        ("As", "", 1, "2"),  # one hole card
        ("As Ad", "Kh Qh Jh Th 9h 8h", 1, "at most 5"),  # too many board cards
        ("As Ad", "Ad Kh 2c", 1, "duplicate"),  # card used twice
        ("As Ad", "", 0, "at least one"),  # no opponents
        ("As Ad", "", 30, "do not fit"),  # more opponents than the deck can supply
    ],
)
def test_invalid_inputs_are_rejected(hole: str, board: str, opponents: int, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        estimate_equity(parse_cards(hole), parse_cards(board), opponents=opponents)


def test_iterations_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        estimate_equity(parse_cards("As Ad"), iterations=0)


def test_exact_enumeration_only_after_the_turn() -> None:
    with pytest.raises(ValueError, match="turn or river"):
        exact_equity_heads_up(parse_cards("As Ad"), parse_cards("Kh Qh Jh"))

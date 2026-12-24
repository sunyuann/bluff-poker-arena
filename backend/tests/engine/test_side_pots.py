"""All-ins, side pots, split pots, odd chips, and runouts: where poker engines hide bugs."""

from backend.engine.actions import Action
from backend.engine.events import Event, PotAwarded, ShowdownRevealed, StreetDealt
from backend.engine.observation import Street
from backend.tests.helpers import awards, play, returned, stacks, start

NO_HELP_BOARD = "2c 7d 9h Js 3c"  # rainbow-ish, no straights or flushes for the test hands


def test_three_way_all_in_short_stack_wins_main_middle_wins_side() -> None:
    # Button 0 (300), SB 1 (500), BB 2 (1000).
    state, _ = start(
        [300, 500, 1000], holes=["Ac Ad", "Kc Kd", "Qc Qd"], board=NO_HELP_BOARD, button=0
    )
    events = play(state, "0: raise 300", "1: raise 500", "2: call")
    assert state.is_complete
    # Main pot: 300 x 3. Side pot: 200 x 2 between seats 1 and 2.
    assert awards(events) == [(900, (0,), (900,)), (400, (1,), (400,))]
    assert stacks(state) == [900, 400, 500]


def test_biggest_stack_scoops_every_pot() -> None:
    state, _ = start(
        [300, 500, 1000], holes=["Kc Kd", "Qc Qd", "Ac Ad"], board=NO_HELP_BOARD, button=0
    )
    events = play(state, "0: raise 300", "1: raise 500", "2: call")
    assert awards(events) == [(900, (2,), (900,)), (400, (2,), (400,))]
    assert stacks(state) == [0, 0, 1800]


def test_main_pot_to_short_stack_side_pot_split() -> None:
    state, _ = start(
        [300, 500, 1000], holes=["Ac Ad", "Kh Kd", "Ks Kc"], board=NO_HELP_BOARD, button=0
    )
    events = play(state, "0: raise 300", "1: raise 500", "2: call")
    assert awards(events) == [(900, (0,), (900,)), (400, (1, 2), (200, 200))]
    assert stacks(state) == [900, 200, 700]


def test_all_in_runout_deals_every_street_without_betting() -> None:
    state, _ = start([500, 500], holes=["Ac Ad", "Kc Kd"], board=NO_HELP_BOARD, button=0)
    events = play(state, "0: raise 500", "1: call")
    streets = [e.street for e in events if isinstance(e, StreetDealt)]
    assert streets == [Street.FLOP, Street.TURN, Street.RIVER]
    shown = [e for e in events if isinstance(e, ShowdownRevealed)]
    assert len(shown) == 2
    assert state.street is Street.SHOWDOWN
    # Each reveal names the five cards that make the hand, hole cards included.
    for reveal in shown:
        assert len(reveal.best) == 5
        assert set(reveal.cards) <= set(reveal.best)


def test_uncalled_part_of_all_in_is_returned_before_showdown() -> None:
    state, _ = start([5000, 300], holes=["Kc Kd", "Ac Ad"], board=NO_HELP_BOARD, button=0)
    events = play(state, "0: raise 5000", "1: call")
    assert returned(events) == [(0, 4700)]
    assert awards(events) == [(600, (1,), (600,))]
    assert stacks(state) == [4700, 600]


def test_folded_players_chips_go_to_pots_they_cannot_win() -> None:
    # Button 0, SB 1, BB 2, UTG 3 (short).
    state, _ = start(
        [1000, 1000, 1000, 200],
        holes=["Kc Kd", "7h 2s", "Qc Qd", "Ac Ad"],
        board=NO_HELP_BOARD,
        button=0,
    )
    play(state, "3: raise 200", "0: raise 600", "1: fold", "2: call")
    events: list[Event] = []
    for _ in range(3):
        events += play(state, "2: check", "0: check")
    # Contributions: 600, 50 (folded), 600, 200.
    # Main pot 650 (seats 0, 2, 3), side pot 800 (seats 0, 2).
    assert awards(events) == [(650, (3,), (650,)), (800, (0,), (800,))]
    assert stacks(state) == [1200, 950, 400, 650]


def test_side_pot_built_on_later_streets_after_a_fold() -> None:
    # Seat 0 is all-in preflop; seats 1 and 2 keep betting, then seat 2 folds.
    state, _ = start(
        [200, 1000, 1000],
        holes=["Ac Ad", "Kc Kd", "Qc Qd"],
        board=NO_HELP_BOARD,
        button=0,
    )
    play(state, "0: raise 200", "1: call", "2: call")
    play(state, "1: bet 300", "2: call")  # flop
    events = play(state, "1: bet 500", "2: fold")  # turn: seat 1 all-in, seat 2 gives up
    assert state.is_complete
    assert returned(events) == [(1, 500)]
    # Main pot 600 to seat 0's aces; seat 2's folded 300 goes into seat 1's side pot.
    assert awards(events) == [(600, (0,), (600,)), (600, (1,), (600,))]
    assert stacks(state) == [600, 1100, 500]


def test_split_pot_odd_chip_goes_left_of_button() -> None:
    # Blinds 25/50, SB folds, the other two chop a 125 pot with a royal on board.
    state, _ = start(
        [1000, 1000, 1000],
        holes=["2c 3d", "4c 5d", "2d 3c"],
        board="As Ks Qs Js Ts",
        button=0,
        small_blind=25,
        big_blind=50,
    )
    events = play(state, "0: call", "1: fold", "2: check")
    for _ in range(3):
        events += play(state, "2: check", "0: check")
    # Seat 2 is closer to the button's left than seat 0, so it gets the odd chip.
    assert awards(events) == [(125, (2, 0), (63, 62))]
    assert stacks(state) == [1012, 975, 1013]


def test_four_way_all_in_with_three_side_pots() -> None:
    # Button 0, SB 1, BB 2, UTG 3. Every stack is different.
    state, _ = start(
        [400, 300, 200, 100],
        holes=["5c 5d", "Kc Kd", "Qc Qd", "Ac Ad"],
        board=NO_HELP_BOARD,
        button=0,
    )
    events = play(state, "3: call", "0: raise 400", "1: call", "2: call")
    pots = [e for e in events if isinstance(e, PotAwarded)]
    # Contributions 400/300/200/100: pots 400, 300, 200, and 100 uncalled back to seat 0.
    assert returned(events) == [(0, 100)]
    assert [(p.amount, p.winners) for p in pots] == [
        (400, (3,)),  # aces win the main pot
        (300, (1,)),  # kings beat queens and fives
        (200, (1,)),  # kings beat fives
    ]
    assert stacks(state) == [100, 500, 0, 400]


def test_two_odd_chips_go_one_each_to_the_first_two_winners_left_of_button() -> None:
    # Seat 1 folds its small blind, leaving 50 dead money. The pot is then 350,
    # which three tied players cannot split evenly: 2 odd chips. Each odd chip
    # goes to a different winner, in order left of the button (seats 2, then 3).
    # The chips are not both handed to one player.
    state, _ = start(
        [1000] * 4,
        holes=["2c 3d", "4c 5d", "6c 7d", "8c 9d"],
        board="As Ks Qs Js Ts",  # royal flush on the board: everyone still in ties
        button=0,
    )
    events = play(state, "3: call", "0: call", "1: fold", "2: check")
    while not state.is_complete:
        events += state.apply_action(Action.check())
    assert awards(events) == [(350, (2, 3, 0), (117, 117, 116))]
    assert stacks(state) == [1016, 950, 1017, 1017]

"""Replay a finished engine hand inside PokerKit, for differential payout checks.

Seat mapping. PokerKit numbers players relative to the button: for N players,
the small blind is index 0, the big blind is index 1, and the button is index
N-1. Heads-up, index 0 is the big blind and index 1 (the button) posts the
small blind, which fits the same rule. So engine seat ``s`` maps to PokerKit
index ``(s - button - 1) % N``, and ``seat_of`` below is the inverse.

Only the chip outcome is compared. Each replay uses the engine's hole cards,
board and voluntary actions, so the card outcome is identical by construction
and any difference must come from the pot and payout logic.

PokerKit is driven step by step. Between player actions it may need a burn
card, a board deal, or a showdown reveal (which comes before the runout when
everyone left is all-in). ``_advance`` performs whichever one is pending.
"""

from __future__ import annotations

from dataclasses import dataclass

from pokerkit import Automation, NoLimitTexasHoldem, State

from backend.engine.actions import ActionType
from backend.engine.cards import FULL_DECK
from backend.engine.state import GameState

# No HOLE_DEALING / BOARD_DEALING / CARD_BURNING automations: we deal the
# engine's exact cards by hand.
_AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
)


@dataclass(frozen=True, slots=True)
class ReplayOutcome:
    stacks: tuple[int, ...]  # final stack for each engine seat


class _Dealer:
    """Feeds the engine's board and spare burn cards to PokerKit on demand."""

    def __init__(self, pk: State, board: list[str], used: set[str]) -> None:
        self.pk = pk
        self._board = board
        self._dealt = 0
        self._spare = [str(card) for card in FULL_DECK if str(card) not in used]

    @property
    def dealt(self) -> int:
        return self._dealt

    def advance(self) -> bool:
        """Perform one pending non-action step. Returns ``False`` if none is pending."""
        pk = self.pk
        if pk.can_burn_card():
            pk.burn_card(self._spare.pop())
            return True
        if pk.can_deal_board():
            count = 3 if self._dealt == 0 else 1  # flop, then turn, then river
            pk.deal_board(" ".join(self._board[self._dealt : self._dealt + count]))
            self._dealt += count
            return True
        if pk.can_show_or_muck_hole_cards():
            # At showdown every live hand is shown (we do not model mucking).
            pk.show_or_muck_hole_cards(True, player_index=pk.showdown_index)
            return True
        return False


def replay_in_pokerkit(state: GameState) -> ReplayOutcome:
    """Play the completed engine hand ``state`` out in PokerKit and return final stacks."""
    if not state.is_complete:
        raise ValueError("can only replay a completed hand")
    n = len(state.players)
    seat_of = [(state.button + 1 + i) % n for i in range(n)]  # PokerKit index -> engine seat
    index_of = {seat: i for i, seat in enumerate(seat_of)}

    pk = NoLimitTexasHoldem.create_state(
        _AUTOMATIONS,
        True,  # ante trimming
        (0,) * n,
        (state.small_blind, state.big_blind),
        state.big_blind,  # minimum bet
        [state.starting_stacks[seat] for seat in seat_of],
        n,
    )
    for seat, player in enumerate(state.players):
        pk.deal_hole(" ".join(str(card) for card in player.hole_cards), player_index=index_of[seat])

    board = [str(card) for card in state.board]
    used = {str(card) for player in state.players for card in player.hole_cards} | set(board)
    dealer = _Dealer(pk, board, used)

    for record in state.history:
        while pk.actor_index is None and dealer.advance():
            pass
        assert pk.actor_index == index_of[record.seat], (
            f"PokerKit expected index {pk.actor_index}, engine seat {record.seat} acted"
        )
        match record.action:
            case ActionType.FOLD:
                pk.fold()
            case ActionType.CHECK | ActionType.CALL:
                pk.check_or_call()
            case ActionType.BET | ActionType.RAISE:
                pk.complete_bet_or_raise_to(record.street_total)

    while pk.status and dealer.advance():
        pass
    assert not pk.status, "PokerKit did not finish the hand"
    assert dealer.dealt == len(board), "PokerKit dealt a different number of board cards"

    stacks = [0] * n
    for seat, index in index_of.items():
        stacks[seat] = pk.stacks[index]
    return ReplayOutcome(tuple(stacks))

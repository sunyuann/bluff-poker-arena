"""No-Limit Texas Hold'em state machine for a single hand.

Lifecycle::

    state, events = GameState.start(names=..., stacks=..., button=0,
                                    small_blind=50, big_blind=100, seed=42)
    while not state.is_complete:
        legal = state.legal_actions()
        events += state.apply_action(some_legal_action)

Seats are indexed ``0..n-1`` and the list always holds every seat at the
table. Seats with no chips are present but not dealt in. Given the same deck
(or seed) and the same actions, a hand always plays out identically.

Rules implemented, with the reasoning:

* **Blinds.** The small blind is the first dealt-in seat left of the button and
  the big blind is the next one. Heads-up is different: the button posts the
  small blind, acts first preflop, and acts last on later streets. A player
  who cannot cover a blind posts what they have and is all-in. Everyone else
  still has to match the full big blind.
* **Minimum raise.** A raise must increase the current bet by at least the
  size of the last *full* bet or raise on this street. At the start of each
  street that size is the big blind, so the smallest bet is one big blind.
  Going all-in for less is always allowed.
* **Incomplete raises.** An all-in that raises by less than a full raise does
  not re-open the betting. A player who has already acted on this street may
  re-raise only if they now face at least one full raise in total. This
  follows the Tournament Directors Association (TDA) rule, so several small
  all-ins can add up to a full raise.
* **Big blind option.** If everyone just calls ("limps") preflop, the big blind
  may still raise. Posting a blind does not count as acting.
* **Uncalled bets.** When a betting round ends, any part of the top wager that
  nobody matched goes back to the player who made it.
* **All-in runouts.** When at most one player can still bet, the rest of the
  board is dealt with no more betting.
* **Side pots and odd chips.** Pots are layered by contribution (see
  ``pots.py``). In a split pot, any odd chips go one at a time to the winners
  closest to the button's left.

Simplifications, called out as limitations: no antes, no burn cards, a moving
button rather than a dead button, and every live hand is shown at showdown
(no mucking).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from backend.engine.actions import Action, ActionType, IllegalActionError, LegalActions
from backend.engine.cards import Card, Deck
from backend.engine.evaluator import best_five, describe, evaluate
from backend.engine.events import (
    BlindPosted,
    Event,
    HandEnded,
    HandStarted,
    HoleCardsDealt,
    PlayerActed,
    PotAwarded,
    ShowdownRevealed,
    StreetDealt,
    UncalledBetReturned,
)
from backend.engine.observation import ActionRecord, PlayerObservation, PublicPlayer, Street
from backend.engine.pots import compute_pots

__all__ = ["GameState", "PlayerState", "Street"]

_CARDS_FOR_STREET = {Street.FLOP: 3, Street.TURN: 1, Street.RIVER: 1}


@dataclass(slots=True)
class PlayerState:
    """Mutable per-seat state inside one hand (engine-internal)."""

    seat: int
    name: str
    stack: int  # chips behind (not yet committed)
    dealt_in: bool
    hole_cards: tuple[Card, ...] = ()
    street_bet: int = 0  # chips committed on the current street
    total_bet: int = 0  # chips committed this hand
    folded: bool = False
    has_acted: bool = False  # voluntarily acted on the current street

    @property
    def is_live(self) -> bool:
        """Still contesting the pot."""
        return self.dealt_in and not self.folded

    @property
    def is_all_in(self) -> bool:
        return self.is_live and self.stack == 0

    @property
    def can_act(self) -> bool:
        return self.is_live and self.stack > 0

    def commit(self, chips: int) -> None:
        self.stack -= chips
        self.street_bet += chips
        self.total_bet += chips


class GameState:
    """The full state of one hand. Construct with :meth:`start`."""

    def __init__(
        self,
        *,
        names: Sequence[str],
        stacks: Sequence[int],
        button: int,
        small_blind: int,
        big_blind: int,
        deck: Deck,
        hand_number: int,
        seed: int | None,
    ) -> None:
        if len(names) != len(stacks):
            raise ValueError("names and stacks must have the same length")
        if not 0 < small_blind <= big_blind:
            raise ValueError("blinds must satisfy 0 < small_blind <= big_blind")
        if any(stack < 0 for stack in stacks):
            raise ValueError("stacks cannot be negative")
        if sum(1 for s in stacks if s > 0) < 2:
            raise ValueError("a hand needs at least two players with chips")
        if not 0 <= button < len(stacks) or stacks[button] <= 0:
            raise ValueError("the button must be on a seat with chips")

        self.hand_number = hand_number
        self.seed = seed
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.button = button
        self.deck = deck
        self.players = [
            PlayerState(seat=i, name=name, stack=stack, dealt_in=stack > 0)
            for i, (name, stack) in enumerate(zip(names, stacks, strict=True))
        ]
        self.starting_stacks = tuple(stacks)
        self.board: list[Card] = []
        self.street = Street.PREFLOP
        self.current_bet = 0
        self.last_raise_size = big_blind
        self.to_act: int | None = None
        self.history: list[ActionRecord] = []
        self.is_complete = False
        self.small_blind_seat = -1
        self.big_blind_seat = -1

    # ------------------------------------------------------------------ setup

    @classmethod
    def start(
        cls,
        *,
        names: Sequence[str],
        stacks: Sequence[int],
        button: int,
        small_blind: int,
        big_blind: int,
        seed: int | None = None,
        deck: Deck | None = None,
        hand_number: int = 1,
    ) -> tuple[GameState, list[Event]]:
        """Create a hand, post blinds, and deal hole cards.

        Pass ``deck`` to stack the cards (tests, replays). Otherwise the deck is
        shuffled from ``seed``.
        """
        state = cls(
            names=names,
            stacks=stacks,
            button=button,
            small_blind=small_blind,
            big_blind=big_blind,
            deck=deck if deck is not None else Deck.shuffled(seed),
            hand_number=hand_number,
            seed=seed,
        )
        return state, state._begin()

    def _begin(self) -> list[Event]:
        dealt = self._dealt_in_seats()
        if len(dealt) == 2:
            sb_seat = self.button
            bb_seat = self._next_dealt_in(sb_seat)
        else:
            sb_seat = self._next_dealt_in(self.button)
            bb_seat = self._next_dealt_in(sb_seat)
        self.small_blind_seat, self.big_blind_seat = sb_seat, bb_seat

        events: list[Event] = [
            HandStarted(
                hand_number=self.hand_number,
                seed=self.seed,
                button=self.button,
                small_blind_seat=sb_seat,
                big_blind_seat=bb_seat,
                small_blind=self.small_blind,
                big_blind=self.big_blind,
                names=tuple(p.name for p in self.players),
                stacks=self.starting_stacks,
                dealt_in=tuple(dealt),
            )
        ]
        for seat, blind, size in (
            (sb_seat, "small", self.small_blind),
            (bb_seat, "big", self.big_blind),
        ):
            player = self.players[seat]
            amount = min(size, player.stack)
            player.commit(amount)
            events.append(BlindPosted(seat=seat, blind=blind, amount=amount))
        # Callers must match the full big blind even if the big blind was short.
        self.current_bet = self.big_blind
        self.last_raise_size = self.big_blind

        # Dealing order doesn't matter with a uniformly shuffled deck. Seat order
        # with two consecutive cards each keeps stacked decks easy to write.
        for seat in dealt:
            player = self.players[seat]
            player.hole_cards = self.deck.deal(2)
            events.append(HoleCardsDealt(seat=seat, cards=player.hole_cards))

        self.to_act = self._next_to_act(after=bb_seat)
        if self.to_act is None:
            events += self._end_betting_round()
        return events

    # ---------------------------------------------------------------- queries

    @property
    def pot(self) -> int:
        """All chips committed this hand, including the current street."""
        return sum(p.total_bet for p in self.players)

    @property
    def total_chips(self) -> int:
        """Chips in stacks plus chips in the pot. Constant throughout a hand."""
        return self.pot + sum(p.stack for p in self.players)

    def legal_actions(self) -> LegalActions:
        if self.to_act is None:
            raise IllegalActionError("no player is due to act")
        player = self.players[self.to_act]
        owed = self._call_target(player) - player.street_bet
        call_amount = min(owed, player.stack)
        max_raise_to = player.street_bet + player.stack

        reopened = not player.has_acted or owed >= self.last_raise_size
        can_raise = player.stack > owed and reopened and self._others_can_wager(player)
        raise_type: ActionType | None = None
        if can_raise:
            raise_type = ActionType.BET if self.current_bet == 0 else ActionType.RAISE

        return LegalActions(
            can_check=owed == 0,
            call_amount=call_amount,
            raise_type=raise_type,
            min_raise_to=min(self.current_bet + self.last_raise_size, max_raise_to),
            max_raise_to=max_raise_to,
        )

    def observation_for(self, seat: int) -> PlayerObservation:
        """Everything ``seat`` may know. Only that seat's own hole cards are included."""
        if seat != self.to_act:
            raise IllegalActionError(f"seat {seat} is not due to act")
        return PlayerObservation(
            hand_number=self.hand_number,
            seat=seat,
            hole_cards=self.players[seat].hole_cards,
            board=tuple(self.board),
            street=self.street,
            button=self.button,
            small_blind=self.small_blind,
            big_blind=self.big_blind,
            pot=self.pot,
            current_bet=self.current_bet,
            players=self.public_players(),
            history=tuple(self.history),
            legal=self.legal_actions(),
        )

    def public_players(self) -> tuple[PublicPlayer, ...]:
        return tuple(
            PublicPlayer(
                seat=p.seat,
                name=p.name,
                stack=p.stack,
                street_bet=p.street_bet,
                total_bet=p.total_bet,
                dealt_in=p.dealt_in,
                folded=p.folded,
                all_in=p.is_all_in,
            )
            for p in self.players
        )

    # ---------------------------------------------------------------- actions

    def apply_action(self, action: Action) -> list[Event]:
        """Apply an action for the player to act. Illegal actions raise
        :class:`IllegalActionError` and leave the state unchanged."""
        if self.is_complete or self.to_act is None:
            raise IllegalActionError("the hand is already complete")
        legal = self.legal_actions()
        if not legal.is_legal(action):
            raise IllegalActionError(f"{action} is not legal here: {legal}")

        player = self.players[self.to_act]
        chips_before = player.stack
        match action.type:
            case ActionType.FOLD:
                player.folded = True
            case ActionType.CHECK:
                pass
            case ActionType.CALL:
                player.commit(legal.call_amount)
            case ActionType.BET | ActionType.RAISE:
                increment = action.amount - self.current_bet
                if increment >= self.last_raise_size:
                    # A full raise: it sets the new minimum raise increment.
                    self.last_raise_size = increment
                self.current_bet = action.amount
                player.commit(action.amount - player.street_bet)
        player.has_acted = True

        added = chips_before - player.stack
        all_in = player.is_all_in and action.type != ActionType.FOLD
        self.history.append(
            ActionRecord(player.seat, self.street, action.type, added, player.street_bet, all_in)
        )
        events: list[Event] = [
            PlayerActed(
                seat=player.seat,
                street=self.street,
                action=action.type,
                added=added,
                street_total=player.street_bet,
                all_in=all_in,
                pot=self.pot,
            )
        ]

        live = [p for p in self.players if p.is_live]
        if len(live) == 1:
            return events + self._award_uncontested(live[0])

        self.to_act = self._next_to_act(after=player.seat)
        if self.to_act is None:
            events += self._end_betting_round()
        return events

    # -------------------------------------------------------------- internals

    def _dealt_in_seats(self) -> list[int]:
        return [p.seat for p in self.players if p.dealt_in]

    def _next_dealt_in(self, seat: int) -> int:
        n = len(self.players)
        for offset in range(1, n + 1):
            candidate = (seat + offset) % n
            if self.players[candidate].dealt_in:
                return candidate
        raise AssertionError("no dealt-in players")  # unreachable: start() validates

    def _others_can_wager(self, player: PlayerState) -> bool:
        """Whether another live player could still put chips in beyond the current bet.

        A player who is all-in, or who is covered by a shorter stack, cannot
        call anything more. A raise is then pointless: nobody can match it, so
        the extra chips would just come back as an uncalled bet. Standard rules
        (and PokerKit) therefore only allow a raise when some opponent could
        call it. Found by the PokerKit differential test.
        """
        return any(
            p.is_live and p.stack > 0 and p.street_bet + p.stack > self.current_bet
            for p in self.players
            if p.seat != player.seat
        )

    def _call_target(self, player: PlayerState) -> int:
        """The street total this player must reach to call.

        Normally that is the current bet. If nobody else can act (everyone else
        is all-in or folded), the player only has to match what live opponents
        actually wagered. That matters when the big blind is all-in for less
        than a full blind: the small blind should not have to pay up to the
        full blind only for the excess to be returned.
        """
        if self._others_can_wager(player):
            return self.current_bet
        highest_live = max(
            p.street_bet for p in self.players if p.is_live and p.seat != player.seat
        )
        return min(self.current_bet, highest_live)

    def _needs_to_act(self, player: PlayerState) -> bool:
        if not player.can_act:
            return False
        if player.street_bet < self._call_target(player):
            return True
        if player.has_acted:
            return False
        # Has not acted but already matches the bet, e.g. the big blind's option
        # or the first player on a new street. They only need to act if someone
        # else could still respond to a bet.
        return self._others_can_wager(player)

    def _next_to_act(self, after: int) -> int | None:
        n = len(self.players)
        for offset in range(1, n + 1):
            candidate = self.players[(after + offset) % n]
            if self._needs_to_act(candidate):
                return candidate.seat
        return None

    def _return_uncalled_bet(self) -> list[Event]:
        ordered = sorted(self.players, key=lambda p: p.street_bet, reverse=True)
        top, second = ordered[0], ordered[1]
        excess = top.street_bet - second.street_bet
        if excess <= 0:
            return []
        top.stack += excess
        top.street_bet -= excess
        top.total_bet -= excess
        return [UncalledBetReturned(seat=top.seat, amount=excess)]

    def _end_betting_round(self) -> list[Event]:
        """Close the current street, then deal the next one or go to showdown.

        Loops through streets with no betting when at most one player can act
        (an all-in runout).
        """
        events: list[Event] = []
        while True:
            events += self._return_uncalled_bet()
            for p in self.players:
                p.street_bet = 0
                p.has_acted = False
            self.current_bet = 0
            self.last_raise_size = self.big_blind

            if self.street == Street.RIVER:
                return events + self._showdown()

            self.street = Street(self.street + 1)
            new_cards = self.deck.deal(_CARDS_FOR_STREET[self.street])
            self.board.extend(new_cards)
            events.append(StreetDealt(self.street, new_cards, tuple(self.board)))

            # After the flop, the first player left of the button acts first.
            self.to_act = self._next_to_act(after=self.button)
            if self.to_act is not None:
                return events

    def _award_uncontested(self, winner: PlayerState) -> list[Event]:
        events = self._return_uncalled_bet()
        amount = self.pot
        winner.stack += amount
        events.append(
            PotAwarded(
                pot_index=0,
                amount=amount,
                winners=(winner.seat,),
                shares=(amount,),
                description="uncontested",
            )
        )
        return events + self._finish()

    def _showdown(self) -> list[Event]:
        self.street = Street.SHOWDOWN
        events: list[Event] = []
        values: dict[int, int] = {}
        for seat in self._in_position_order(p.seat for p in self.players if p.is_live):
            player = self.players[seat]
            seven = (*player.hole_cards, *self.board)
            value = evaluate(seven)
            values[seat] = value
            events.append(
                ShowdownRevealed(seat, player.hole_cards, value, describe(value), best_five(seven))
            )

        contributions = {p.seat: p.total_bet for p in self.players}
        for index, pot in enumerate(compute_pots(contributions, values.keys())):
            best = max(values[s] for s in pot.eligible)
            winners = self._in_position_order(s for s in pot.eligible if values[s] == best)
            shares = _split(pot.amount, len(winners))
            for seat, share in zip(winners, shares, strict=True):
                self.players[seat].stack += share
            events.append(
                PotAwarded(index, pot.amount, tuple(winners), tuple(shares), describe(best))
            )
        return events + self._finish()

    def _in_position_order(self, seats: Iterable[int]) -> list[int]:
        """Sort seats by distance clockwise from the button (left of button first)."""
        n = len(self.players)
        return sorted(seats, key=lambda s: (s - self.button - 1) % n)

    def _finish(self) -> list[Event]:
        self.is_complete = True
        self.to_act = None
        stacks = tuple(p.stack for p in self.players)
        net = tuple(s - start for s, start in zip(stacks, self.starting_stacks, strict=True))
        return [HandEnded(hand_number=self.hand_number, stacks=stacks, net=net)]


def _split(amount: int, ways: int) -> list[int]:
    """Split chips as evenly as possible. Any odd chips go to the earliest winners."""
    share, odd = divmod(amount, ways)
    return [share + (1 if i < odd else 0) for i in range(ways)]

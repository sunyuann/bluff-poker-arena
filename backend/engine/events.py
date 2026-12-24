"""Immutable game events.

The engine *returns* events and never performs I/O. Later phases put them on
one event bus that feeds the WebSocket stream, the database, and the replay
system.

Every event says who may see it via :meth:`Event.visible_to`. Hole cards and
bot reasoning are private to one seat. Spectator views (seat ``None``) see
everything.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from backend.engine.actions import ActionType
from backend.engine.cards import Card
from backend.engine.observation import Street


@dataclass(frozen=True, slots=True)
class Event:
    kind: ClassVar[str] = "event"

    def visible_to(self, seat: int | None) -> bool:
        """Whether a player in ``seat`` may see this event (``None`` = spectator)."""
        return True


@dataclass(frozen=True, slots=True)
class HandStarted(Event):
    kind: ClassVar[str] = "hand_started"
    hand_number: int
    seed: int | None
    button: int
    small_blind_seat: int
    big_blind_seat: int
    small_blind: int
    big_blind: int
    names: tuple[str, ...]
    stacks: tuple[int, ...]  # stacks before blinds, indexed by seat
    dealt_in: tuple[int, ...]  # seats playing this hand


@dataclass(frozen=True, slots=True)
class BlindPosted(Event):
    kind: ClassVar[str] = "blind_posted"
    seat: int
    blind: str  # "small" or "big"
    amount: int  # may be short of the blind if the player is all-in


@dataclass(frozen=True, slots=True)
class HoleCardsDealt(Event):
    kind: ClassVar[str] = "hole_cards_dealt"
    seat: int
    cards: tuple[Card, ...]

    def visible_to(self, seat: int | None) -> bool:
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class StreetDealt(Event):
    kind: ClassVar[str] = "street_dealt"
    street: Street
    cards: tuple[Card, ...]  # newly dealt cards
    board: tuple[Card, ...]  # full board after dealing


@dataclass(frozen=True, slots=True)
class PlayerActed(Event):
    kind: ClassVar[str] = "player_acted"
    seat: int
    street: Street
    action: ActionType
    added: int  # chips moved from stack into the pot by this action
    street_total: int  # player's total wager on this street afterwards
    all_in: bool
    pot: int  # total pot after the action


@dataclass(frozen=True, slots=True)
class UncalledBetReturned(Event):
    kind: ClassVar[str] = "uncalled_bet_returned"
    seat: int
    amount: int


@dataclass(frozen=True, slots=True)
class ShowdownRevealed(Event):
    kind: ClassVar[str] = "showdown_revealed"
    seat: int
    cards: tuple[Card, ...]
    hand_value: int
    description: str
    best: tuple[Card, ...] = ()  # the five cards (hole + board) that make the hand


@dataclass(frozen=True, slots=True)
class PotAwarded(Event):
    kind: ClassVar[str] = "pot_awarded"
    pot_index: int  # 0 = main pot, 1+ = side pots
    amount: int
    winners: tuple[int, ...]
    shares: tuple[int, ...]  # chips won by each winner, same order
    description: str  # winning hand, or "uncontested"


@dataclass(frozen=True, slots=True)
class HandEnded(Event):
    kind: ClassVar[str] = "hand_ended"
    hand_number: int
    stacks: tuple[int, ...]
    net: tuple[int, ...]  # chip change per seat this hand


# --- Events produced outside the engine (by whatever drives the bots) -------


@dataclass(frozen=True, slots=True)
class ActionCorrected(Event):
    kind: ClassVar[str] = "action_corrected"
    seat: int
    requested: str
    applied: str
    reason: str


@dataclass(frozen=True, slots=True)
class BotReasoning(Event):
    kind: ClassVar[str] = "bot_reasoning"
    seat: int
    text: str

    def visible_to(self, seat: int | None) -> bool:
        # Reasoning can mention the bot's own cards, so opponents must not see it.
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class DecisionInsight(Event):
    """Structured decision telemetry for the spectator Decision Lab.

    Mirrors :class:`backend.bots.base.Insight` plus seat/action/pot context.
    Same visibility rules as :class:`BotReasoning` (hole-card-adjacent).
    """

    kind: ClassVar[str] = "decision_insight"
    seat: int
    action: str
    amount: int
    pot: int
    street: Street
    equity: float | None = None
    pot_odds: float | None = None
    call_threshold: float | None = None
    raise_threshold: float | None = None
    tag: str = ""
    mix: tuple[tuple[str, float], ...] = ()
    confidence: float | None = None
    training_iterations: int | None = None
    # CFR strategy map: one (fold, passive, aggressive) row per hand bucket at
    # this exact spot, plus the bucket the bot actually held.
    heat: tuple[tuple[float, ...], ...] = ()
    heat_bucket: int | None = None
    heat_kind: str = ""  # blueprint-preflop | blueprint-postflop | river-resolve
    visits: float | None = None  # reach-weighted visit mass of the infoset
    # Live subgame solve (river re-solve) telemetry.
    solve_iters: int | None = None
    solve_ms: float | None = None
    exploit_pct: float | None = None
    # Learned read on the opponent(s) and the pre-adjustment mix.
    read_who: str = ""
    read_fold: float | None = None
    read_aggr: float | None = None
    read_confidence: float | None = None
    base_mix: tuple[tuple[str, float], ...] = ()

    def visible_to(self, seat: int | None) -> bool:
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class RangeUpdate(Event):
    """Posterior range for one seat after a public action (or new board card).

    Built from public information only, so every seat may see it. ``mass`` is
    the probability of each of the 169 starting-hand classes in a flat 13x13
    grid (row-major, pairs on the diagonal, suited above, offsuit below).
    """

    kind: ClassVar[str] = "range_update"
    seat: int
    street: Street
    mass: tuple[float, ...]
    combos: float  # effective number of combos left (of 1,326)
    strength: float  # mean hand-strength percentile of the range
    cause: str  # fold-free action label, or "board"


@dataclass(frozen=True, slots=True)
class TableTalk(Event):
    kind: ClassVar[str] = "table_talk"
    seat: int
    text: str
    to: int | None = None  # seat being addressed, if any
    mood: str = ""  # face the speaker pulls while talking (calm, smug, mad...)


@dataclass(frozen=True, slots=True)
class Narration(Event):
    """The table's narrator: public commentary on the board, all-ins and showdowns."""

    kind: ClassVar[str] = "narration"
    text: str
    cue: str = ""  # street | allin | showdown | revenge | feud


@dataclass(frozen=True, slots=True)
class PlayerToAct(Event):
    """Public cue that ``seat`` is deciding — bots and humans alike.

    Lets the live UI highlight the actor before the decision lands. Emitted
    immediately before :meth:`Bot.decide` (and before :class:`AwaitingAction`
    for human seats).
    """

    kind: ClassVar[str] = "player_to_act"
    seat: int


@dataclass(frozen=True, slots=True)
class AwaitingAction(Event):
    """Published when a human seat must act (sit-and-play).

    Spectators see the public fields; hole cards are only for that seat (and
    spectator feeds used by the human client).
    """

    kind: ClassVar[str] = "awaiting_action"
    seat: int
    hole_cards: tuple[Card, ...]
    board: tuple[Card, ...]
    street: Street
    pot: int
    to_call: int
    can_check: bool
    call_amount: int
    raise_type: str | None  # "bet", "raise", or None
    min_raise_to: int
    max_raise_to: int
    legal: tuple[str, ...]  # action type strings

    def visible_to(self, seat: int | None) -> bool:
        return seat is None or seat == self.seat


@dataclass(frozen=True, slots=True)
class TiltStarted(Event):
    """A personality bot entered tilt after a big loss."""

    kind: ClassVar[str] = "tilt_started"
    seat: int
    hands_remaining: int
    loss_bb: float


@dataclass(frozen=True, slots=True)
class StreetEquities(Event):
    """TV-style runout equity for live known holes (spectator overlay).

    Shares sum to 1 among ``seats``. Postflop snapshots are exact enumerations;
    preflop is Monte Carlo. Folded seats are omitted.

    Sit-and-play humans never see this — only the open spectator feed.
    """

    kind: ClassVar[str] = "street_equities"
    street: Street
    seats: tuple[int, ...]
    equities: tuple[float, ...]
    samples: int
    exact: bool

    def visible_to(self, seat: int | None) -> bool:
        return seat is None

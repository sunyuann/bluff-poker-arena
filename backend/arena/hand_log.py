"""Render events as a human-readable hand history (spectator view)."""

from __future__ import annotations

from collections.abc import Sequence

from backend.engine.actions import ActionType
from backend.engine.cards import format_cards
from backend.engine.events import (
    ActionCorrected,
    BlindPosted,
    BotReasoning,
    Event,
    HandEnded,
    HandStarted,
    HoleCardsDealt,
    PlayerActed,
    PotAwarded,
    ShowdownRevealed,
    StreetDealt,
    StreetEquities,
    TableTalk,
    UncalledBetReturned,
)


class HandLogFormatter:
    """Turns events into text lines. Remembers seat names from ``HandStarted``."""

    def __init__(self, show_reasoning: bool = True) -> None:
        self.show_reasoning = show_reasoning
        self._names: Sequence[str] = ()

    def _name(self, seat: int) -> str:
        return self._names[seat] if seat < len(self._names) else f"Seat {seat}"

    def format(self, event: Event) -> str | None:
        match event:
            case HandStarted():
                self._names = event.names
                return (
                    f"\n=== Hand #{event.hand_number}  blinds {event.small_blind}/"
                    f"{event.big_blind}  button: {self._name(event.button)} ==="
                )
            case BlindPosted():
                return f"{self._name(event.seat)} posts {event.blind} blind {event.amount}"
            case HoleCardsDealt():
                return f"  {self._name(event.seat)} dealt [{format_cards(event.cards)}]"
            case StreetDealt():
                return f"--- {event.street.label.upper()} [{format_cards(event.board)}]"
            case PlayerActed():
                return self._format_action(event)
            case UncalledBetReturned():
                return f"Uncalled {event.amount} returned to {self._name(event.seat)}"
            case ShowdownRevealed():
                return (
                    f"{self._name(event.seat)} shows [{format_cards(event.cards)}] "
                    f"({event.description})"
                )
            case PotAwarded():
                pot = "main pot" if event.pot_index == 0 else f"side pot {event.pot_index}"
                if len(event.winners) == 1:
                    winner = self._name(event.winners[0])
                    return f"{winner} wins {pot} of {event.amount} ({event.description})"
                shares = ", ".join(
                    f"{self._name(s)} {share}"
                    for s, share in zip(event.winners, event.shares, strict=True)
                )
                return f"Split {pot} of {event.amount}: {shares} ({event.description})"
            case HandEnded():
                return None
            case BotReasoning():
                if not self.show_reasoning:
                    return None
                return f"    [{self._name(event.seat)} thinks: {event.text}]"
            case TableTalk():
                return f'{self._name(event.seat)}: "{event.text}"'
            case ActionCorrected():
                return f"  ! {self._name(event.seat)}: {event.reason}"
            case StreetEquities():
                bits = [
                    f"{self._name(seat)} {eq:.0%}"
                    for seat, eq in zip(event.seats, event.equities, strict=True)
                ]
                kind = "exact" if event.exact else "sim"
                return f"    equity ({event.street.label}, {kind}): " + ", ".join(bits)
        return None

    def _format_action(self, event: PlayerActed) -> str:
        who = self._name(event.seat)
        suffix = " (all-in)" if event.all_in else ""
        match event.action:
            case ActionType.FOLD | ActionType.CHECK:
                return f"{who} {event.action}s"
            case ActionType.CALL:
                return f"{who} calls {event.added}{suffix}"
            case ActionType.BET:
                return f"{who} bets {event.street_total}{suffix}"
            case ActionType.RAISE:
                return f"{who} raises to {event.street_total}{suffix}"

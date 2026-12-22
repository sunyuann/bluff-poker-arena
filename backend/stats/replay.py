"""Derive per-seat poker stats from a spectator event stream."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class HandSeatStats:
    """Incremental counters for one seat in one hand."""

    vpip_opportunity: int = 0
    vpip: int = 0
    pfr_opportunity: int = 0
    pfr: int = 0
    aggressive_actions: int = 0
    bluff_actions: int = 0
    tilt_events: int = 0


def analyze_hand_events(events: list[dict[str, Any]]) -> dict[int, HandSeatStats]:
    """Compute VPIP/PFR/bluff/tilt counters keyed by seat.

    Definitions (cash-game style, blinds do not count as voluntary):

    * **VPIP opportunity** — seat was dealt in.
    * **VPIP** — seat put chips in voluntarily preflop (call / bet / raise).
    * **PFR** — seat bet or raised preflop.
    * **Bluff** — a ``bot_reasoning`` line that mentions bluffing (personality bots).
    * **Tilt** — a ``tilt_started`` event for that seat.
    """
    dealt: set[int] = set()
    stats: dict[int, HandSeatStats] = {}

    def seat_stats(seat: int) -> HandSeatStats:
        if seat not in stats:
            stats[seat] = HandSeatStats()
        return stats[seat]

    for event in events:
        kind = event.get("kind")
        if kind == "hand_started":
            dealt = set(event.get("dealt_in") or [])
            for seat in dealt:
                s = seat_stats(seat)
                s.vpip_opportunity = 1
                s.pfr_opportunity = 1
        elif kind == "player_acted":
            seat = int(event["seat"])
            street = str(event.get("street", ""))
            action = str(event.get("action", ""))
            added = int(event.get("added") or 0)
            s = seat_stats(seat)
            if action in {"bet", "raise"}:
                s.aggressive_actions += 1
            if street == "preflop" and seat in dealt:
                if action in {"call", "bet", "raise"} and added > 0:
                    s.vpip = 1
                if action in {"bet", "raise"}:
                    s.pfr = 1
        elif kind == "bot_reasoning":
            text = str(event.get("text", "")).lower()
            if "bluff" in text:
                seat_stats(int(event["seat"])).bluff_actions += 1
        elif kind == "tilt_started":
            seat_stats(int(event["seat"])).tilt_events += 1

    return stats

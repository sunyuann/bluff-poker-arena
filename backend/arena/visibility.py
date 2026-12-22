"""Filter spectator/human event feeds by seat visibility."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from backend.arena.serialize import event_from_dict, event_to_dict
from backend.engine.events import Event


def event_visible_to_seat(event: Event, seat: int | None) -> bool:
    """``seat=None`` is the open spectator feed; otherwise a human/bot seat."""
    return event.visible_to(seat)


def filter_event_dicts(
    events: Sequence[Event] | Sequence[dict[str, Any]],
    seat: int | None,
) -> list[dict[str, Any]]:
    """Return JSON event dicts the given seat (or spectator) may see."""
    out: list[dict[str, Any]] = []
    for item in events:
        if isinstance(item, Event):
            event = item
            payload = event_to_dict(event)
        else:
            try:
                event = event_from_dict(item)
            except Exception:
                # Unknown / partial payloads stay only on the spectator feed.
                if seat is None:
                    out.append(item)
                continue
            payload = item
        if event_visible_to_seat(event, seat):
            out.append(payload)
    return out


def redact_live_holes(
    live: dict[str, Any] | None,
    seat: int | None,
) -> dict[str, Any] | None:
    """Hide opponent hole cards unless this is the spectator feed."""
    if live is None or seat is None:
        return live
    holes = live.get("hole_cards")
    if not isinstance(holes, list):
        return live
    redacted = [cards if i == seat else None for i, cards in enumerate(holes)]
    return {**live, "hole_cards": redacted}

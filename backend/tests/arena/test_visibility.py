"""Seat visibility filtering for sit-and-play feeds."""

from __future__ import annotations

from backend.arena.visibility import filter_event_dicts, redact_live_holes
from backend.engine.cards import parse_cards
from backend.engine.events import HoleCardsDealt, StreetEquities
from backend.engine.observation import Street


def test_street_equities_spectator_only() -> None:
    event = StreetEquities(
        street=Street.FLOP,
        seats=(0, 1),
        equities=(0.6, 0.4),
        samples=0,
        exact=True,
    )
    assert event.visible_to(None)
    assert not event.visible_to(0)
    assert filter_event_dicts([event], None)
    assert filter_event_dicts([event], 0) == []


def test_hole_cards_private_to_seat() -> None:
    dealt = HoleCardsDealt(seat=1, cards=parse_cards("As Kd"))
    assert filter_event_dicts([dealt], 1)
    assert filter_event_dicts([dealt], 0) == []
    assert filter_event_dicts([dealt], None)


def test_redact_live_holes_for_human() -> None:
    live = {
        "hole_cards": [["As", "Kd"], ["Qh", "Qc"], None],
        "pot": 100,
    }
    redacted = redact_live_holes(live, 0)
    assert redacted is not None
    assert redacted["hole_cards"] == [["As", "Kd"], None, None]
    assert redact_live_holes(live, None) == live

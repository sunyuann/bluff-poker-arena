"""Event bus and serialization tests."""

from __future__ import annotations

import asyncio
from typing import Any

from backend.arena.event_bus import EventBus
from backend.arena.serialize import event_from_dict, event_to_dict
from backend.engine.actions import ActionType
from backend.engine.cards import parse_cards
from backend.engine.events import (
    HandStarted,
    HoleCardsDealt,
    PlayerActed,
    ShowdownRevealed,
    StreetDealt,
)
from backend.engine.observation import Street


def test_event_round_trip() -> None:
    started = HandStarted(
        hand_number=1,
        seed=9,
        button=0,
        small_blind_seat=0,
        big_blind_seat=1,
        small_blind=50,
        big_blind=100,
        names=("A", "B"),
        stacks=(1000, 1000),
        dealt_in=(0, 1),
    )
    restored = event_from_dict(event_to_dict(started))
    assert isinstance(restored, HandStarted)
    assert restored.names == ("A", "B")
    assert restored.seed == 9

    dealt = HoleCardsDealt(seat=0, cards=parse_cards("As Kd"))
    restored_dealt = event_from_dict(event_to_dict(dealt))
    assert isinstance(restored_dealt, HoleCardsDealt)
    assert restored_dealt.cards == dealt.cards

    street = StreetDealt(
        street=Street.FLOP, cards=parse_cards("Ah 2c 3d"), board=parse_cards("Ah 2c 3d")
    )
    restored_street = event_from_dict(event_to_dict(street))
    assert isinstance(restored_street, StreetDealt)
    assert restored_street.street is Street.FLOP

    acted = PlayerActed(
        seat=1,
        street=Street.PREFLOP,
        action=ActionType.RAISE,
        added=200,
        street_total=300,
        all_in=False,
        pot=450,
    )
    restored_acted = event_from_dict(event_to_dict(acted))
    assert isinstance(restored_acted, PlayerActed)
    assert restored_acted.action is ActionType.RAISE


def test_showdown_best_five_survives_a_round_trip() -> None:
    reveal = ShowdownRevealed(
        seat=2,
        cards=parse_cards("Ah Kh"),
        hand_value=0,
        description="Flush, Ace high",
        best=parse_cards("Ah Kh 2h 7h 9h"),
    )
    assert event_to_dict(reveal)["best"] == ["Ah", "Kh", "2h", "7h", "9h"]
    restored = event_from_dict(event_to_dict(reveal))
    assert isinstance(restored, ShowdownRevealed)
    assert restored.best == reveal.best

    # Hands saved before `best` existed still load, with no highlight.
    old = event_to_dict(reveal)
    del old["best"]
    legacy = event_from_dict(old)
    assert isinstance(legacy, ShowdownRevealed)
    assert legacy.best == ()


def test_event_bus_notifies_listeners() -> None:
    bus = EventBus()
    seen: list[str] = []
    bus.subscribe(lambda e, meta: seen.append(e.kind))
    bus.publish(
        HandStarted(
            hand_number=1,
            seed=0,
            button=0,
            small_blind_seat=0,
            big_blind_seat=1,
            small_blind=50,
            big_blind=100,
            names=("A", "B"),
            stacks=(1, 1),
            dealt_in=(0, 1),
        ),
        table_id="t1",
    )
    assert seen == ["hand_started"]


def test_event_bus_queue() -> None:
    bus = EventBus()
    queue = bus.subscribe_queue()
    bus.publish(
        HandStarted(
            hand_number=2,
            seed=0,
            button=0,
            small_blind_seat=0,
            big_blind_seat=1,
            small_blind=50,
            big_blind=100,
            names=("A", "B"),
            stacks=(1, 1),
            dealt_in=(0, 1),
        ),
        table_id="t2",
    )

    async def read() -> dict[str, Any]:
        return await queue.get()

    envelope = asyncio.run(read())
    assert envelope["event"]["kind"] == "hand_started"
    assert envelope["meta"]["table_id"] == "t2"
    assert envelope["meta"]["seq"] == 1


def test_event_bus_seq_is_monotonic() -> None:
    bus = EventBus()
    started = HandStarted(
        hand_number=1,
        seed=0,
        button=0,
        small_blind_seat=0,
        big_blind_seat=1,
        small_blind=50,
        big_blind=100,
        names=("A", "B"),
        stacks=(1, 1),
        dealt_in=(0, 1),
    )
    assert bus.publish(started, table_id="a") == 1
    assert bus.publish(started, table_id="a") == 2
    assert bus.publish(started, table_id="b") == 3

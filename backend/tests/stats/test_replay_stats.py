"""VPIP / PFR / bluff / tilt counters from event streams."""

from __future__ import annotations

from typing import Any

from backend.stats.replay import analyze_hand_events


def test_vpip_pfr_and_bluff_from_events() -> None:
    events = [
        {
            "kind": "hand_started",
            "dealt_in": [0, 1],
            "names": ["A", "B"],
            "button": 0,
            "small_blind": 50,
            "big_blind": 100,
            "hand_number": 1,
            "stacks": [1000, 1000],
            "seed": 1,
            "small_blind_seat": 0,
            "big_blind_seat": 1,
        },
        {
            "kind": "player_acted",
            "seat": 0,
            "street": "preflop",
            "action": "raise",
            "added": 200,
            "street_total": 200,
            "all_in": False,
            "pot": 350,
        },
        {
            "kind": "bot_reasoning",
            "seat": 0,
            "text": "AhKd: equity 42%; bluffing (15%) -> raise to 200",
        },
        {
            "kind": "player_acted",
            "seat": 1,
            "street": "preflop",
            "action": "fold",
            "added": 0,
            "street_total": 100,
            "all_in": False,
            "pot": 350,
        },
        {"kind": "tilt_started", "seat": 1, "hands_remaining": 4, "loss_bb": 22.0},
    ]
    stats = analyze_hand_events(events)
    assert stats[0].vpip == 1
    assert stats[0].pfr == 1
    assert stats[0].bluff_actions == 1
    assert stats[0].aggressive_actions == 1
    assert stats[1].vpip == 0
    assert stats[1].pfr == 0
    assert stats[1].tilt_events == 1


def test_check_is_not_vpip() -> None:
    events: list[dict[str, Any]] = [
        {"kind": "hand_started", "dealt_in": [0, 1]},
        {
            "kind": "player_acted",
            "seat": 0,
            "street": "preflop",
            "action": "check",
            "added": 0,
            "street_total": 100,
            "all_in": False,
            "pot": 150,
        },
    ]
    stats = analyze_hand_events(events)
    assert stats[0].vpip_opportunity == 1
    assert stats[0].vpip == 0
    assert stats[0].pfr == 0

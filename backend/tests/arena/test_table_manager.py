"""Table manager, persistence, and tournament tests."""

from __future__ import annotations

from collections.abc import Callable

from backend.arena.event_bus import EventBus
from backend.arena.match import MatchConfig
from backend.arena.table_manager import TableManager
from backend.arena.tournament import Tournament
from backend.bots.random_bot import RandomBot
from backend.bots.rule_bot import RuleBot
from backend.storage.db import get_session, reset_engine
from backend.storage.repository import HandRepository


def _manager() -> TableManager:
    reset_engine()
    return TableManager(EventBus(), db_url="sqlite://", persist=True)


def test_table_manager_plays_and_persists_hands() -> None:
    manager = _manager()
    bots = [RuleBot("Rule"), RandomBot("Rand", seed=1)]
    managed = manager.create_table(
        bots, MatchConfig(seed=2, starting_stack=1_000), table_id="cash-1"
    )
    result = manager.play_hands("cash-1", 25)
    assert result.hands_played == 25
    assert managed.hands_played == 25

    with get_session("sqlite://") as session:
        repo = HandRepository(session)
        hands = repo.list_hands(table_id="cash-1")
        assert len(hands) == 25
        board = repo.leaderboard()
        assert {row["name"] for row in board} == {"Rule", "Rand"}
        assert sum(row["hands_played"] for row in board) == 50  # 25 each
        hand_id = hands[0].id
        assert hand_id is not None
        replay = repo.replay_events(hand_id)
        assert replay is not None
        assert replay[0]["kind"] == "hand_started"
        assert any(e["kind"] == "hand_ended" for e in replay)


def test_pause_and_step_advances_one_action() -> None:
    import time

    from backend.engine.events import PlayerActed

    manager = _manager()
    manager.create_table(
        [RuleBot("A"), RuleBot("B")],
        MatchConfig(seed=12, starting_stack=500),
        table_id="teach",
    )
    acted = 0

    def count(event: object, _meta: object) -> None:
        nonlocal acted
        if isinstance(event, PlayerActed):
            acted += 1

    def wait_until(pred: Callable[[], bool], timeout: float = 2.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            time.sleep(0.02)
        return bool(pred())

    manager.bus.subscribe(count)
    manager.start("teach", pause_s=0.0, action_delay_s=0.0)
    manager.pause("teach")
    assert wait_until(lambda: manager.tables["teach"].paused)
    # Let the table park on a gate (deal or pre-turn).
    time.sleep(0.15)
    baseline = acted
    # One Next may only acknowledge a deal; keep stepping until an action lands.
    for _ in range(4):
        manager.step("teach")
        if wait_until(lambda: acted > baseline, timeout=1.0):
            break
    assert acted == baseline + 1
    parked = acted
    time.sleep(0.2)
    assert acted == parked  # still frozen
    for _ in range(4):
        manager.step("teach")
        if wait_until(lambda: acted > parked, timeout=1.0):
            break
    assert acted == parked + 1
    manager.resume("teach")
    assert wait_until(lambda: acted > parked + 1)
    manager.stop("teach")


def test_set_pacing_updates_live_table() -> None:
    manager = _manager()
    manager.create_table(
        [RuleBot("A"), RuleBot("B")],
        MatchConfig(seed=9, starting_stack=500),
        table_id="pace",
    )
    manager.start("pace", pause_s=1.0, action_delay_s=0.5)
    manager.set_pacing("pace", action_delay_s=0.2, pause_s=0.1)
    assert manager.tables["pace"].match.action_delay_s == 0.2
    assert manager.tables["pace"].pause_s == 0.1
    manager.stop("pace")


def test_background_table_start_stop() -> None:
    manager = _manager()
    manager.create_table(
        [RuleBot("A"), RuleBot("B")],
        MatchConfig(seed=3, starting_stack=500),
        table_id="bg",
    )
    manager.start("bg", pause_s=0.0, action_delay_s=0.0)
    assert manager.status("bg")["running"] is True
    # Give it a moment to play at least one hand.
    import time

    deadline = time.time() + 3
    while manager.tables["bg"].hands_played < 1 and time.time() < deadline:
        time.sleep(0.05)
    manager.stop("bg")
    assert manager.status("bg")["running"] is False
    assert manager.tables["bg"].hands_played >= 1


def test_tournament_freezeout() -> None:
    bus = EventBus()
    seen: list[str] = []
    bus.subscribe(lambda e, meta: seen.append(meta.get("mode", "")))
    bots = [RandomBot("A", seed=1), RandomBot("B", seed=2), RandomBot("C", seed=3)]
    result = Tournament(
        bots,
        MatchConfig(starting_stack=300, seed=4, reset_stacks=False),
        bus=bus,
        tournament_id="t1",
    ).run(max_hands=500)
    assert result.hands_played >= 1
    assert result.hands_played <= 500
    assert sum(1 for s in result.final_stacks if s > 0) >= 1
    assert "tournament" in seen

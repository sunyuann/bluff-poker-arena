"""Run continuous cash-game tables and publish every event on the bus."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TypedDict

from backend.arena.event_bus import EventBus
from backend.arena.match import EventListener, Match, MatchConfig, MatchResult
from backend.bots.base import Bot
from backend.engine.events import Event, HandEnded, HandStarted
from backend.storage.db import get_session, init_db
from backend.storage.repository import HandRepository

logger = logging.getLogger(__name__)


class TableStatusDict(TypedDict):
    table_id: str
    running: bool
    hands_played: int
    players: list[str]
    stacks: list[int]
    blinds: list[int]


@dataclass
class ManagedTable:
    table_id: str
    bots: list[Bot]
    config: MatchConfig
    match: Match
    hands_played: int = 0
    running: bool = False
    _thread: threading.Thread | None = field(default=None, repr=False)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _hand_events: list[Event] = field(default_factory=list, repr=False)
    _corr_baseline: list[int] = field(default_factory=list, repr=False)
    _err_baseline: list[int] = field(default_factory=list, repr=False)


class TableManager:
    """Owns one or more cash-game tables that can run in the background."""

    def __init__(
        self,
        bus: EventBus | None = None,
        *,
        db_url: str | None = None,
        persist: bool = True,
    ) -> None:
        self.bus = bus or EventBus()
        self.db_url = db_url
        self.persist = persist
        self.tables: dict[str, ManagedTable] = {}
        if persist:
            init_db(db_url)

    def create_table(
        self,
        bots: Sequence[Bot],
        config: MatchConfig | None = None,
        *,
        table_id: str | None = None,
    ) -> ManagedTable:
        tid = table_id or f"table-{uuid.uuid4().hex[:8]}"
        if tid in self.tables:
            raise ValueError(f"table {tid!r} already exists")
        cfg = config or MatchConfig()
        managed = ManagedTable(
            table_id=tid,
            bots=list(bots),
            config=cfg,
            match=Match(bots, cfg, listeners=[self._make_listener(tid)]),
        )
        self.tables[tid] = managed
        return managed

    def _make_listener(self, table_id: str) -> EventListener:
        def listener(event: Event) -> None:
            managed = self.tables[table_id]
            if isinstance(event, HandStarted):
                managed._hand_events = [event]
                managed._corr_baseline = [p.corrections for p in managed.match.result.players]
                managed._err_baseline = [p.errors for p in managed.match.result.players]
            else:
                managed._hand_events.append(event)
            self.bus.publish(event, table_id=table_id)
            if isinstance(event, HandEnded):
                managed.hands_played += 1
                if self.persist:
                    self._persist_hand(table_id, managed)

        return listener

    def _persist_hand(self, table_id: str, managed: ManagedTable) -> None:
        try:
            corr = [
                p.corrections - b
                for p, b in zip(managed.match.result.players, managed._corr_baseline, strict=True)
            ]
            err = [
                p.errors - b
                for p, b in zip(managed.match.result.players, managed._err_baseline, strict=True)
            ]
            with get_session(self.db_url) as session:
                HandRepository(session).save_hand(
                    table_id=table_id,
                    events=managed._hand_events,
                    corrections=corr,
                    errors=err,
                )
        except Exception:
            logger.exception("failed to persist hand on %s", table_id)

    def play_hands(self, table_id: str, num_hands: int) -> MatchResult:
        """Run ``num_hands`` synchronously (tests and one-shot jobs)."""
        managed = self.tables[table_id]
        return managed.match.run(num_hands)

    def start(self, table_id: str, *, hands_per_burst: int = 1, pause_s: float = 0.0) -> None:
        """Start a background thread that plays hands until :meth:`stop`."""
        managed = self.tables[table_id]
        if managed.running:
            raise RuntimeError(f"table {table_id} is already running")
        managed._stop.clear()
        managed.running = True

        def loop() -> None:
            try:
                while not managed._stop.is_set():
                    if not managed.match.play_hand():
                        break
                    if pause_s > 0:
                        managed._stop.wait(pause_s)
            finally:
                managed.running = False

        managed._thread = threading.Thread(target=loop, name=f"table-{table_id}", daemon=True)
        managed._thread.start()

    def stop(self, table_id: str, *, join_timeout: float = 5.0) -> None:
        managed = self.tables[table_id]
        managed._stop.set()
        if managed._thread is not None:
            managed._thread.join(timeout=join_timeout)
        managed.running = False

    def status(self, table_id: str) -> TableStatusDict:
        managed = self.tables[table_id]
        return {
            "table_id": managed.table_id,
            "running": managed.running,
            "hands_played": managed.hands_played,
            "players": [b.name for b in managed.bots],
            "stacks": list(managed.match.table.stacks),
            "blinds": [managed.config.small_blind, managed.config.big_blind],
        }

    def list_tables(self) -> list[TableStatusDict]:
        return [self.status(tid) for tid in self.tables]

"""Run continuous cash-game tables and publish every event on the bus."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypedDict

from backend.arena.event_bus import EventBus
from backend.arena.match import EventListener, Match, MatchConfig, MatchResult
from backend.arena.visibility import filter_event_dicts, redact_live_holes
from backend.bots.base import Bot
from backend.engine.events import Event, HandEnded, HandStarted
from backend.storage.db import get_session, init_db
from backend.storage.repository import HandRepository

logger = logging.getLogger(__name__)


class TableStatusDict(TypedDict):
    table_id: str
    running: bool
    paused: bool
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
    # Inter-hand gap; mutable so POST /pace can change it while running.
    pause_s: float = 3.0
    # Spectator teaching mode: when set, the table waits for step/resume.
    paused: bool = False
    _thread: threading.Thread | None = field(default=None, repr=False)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _step: threading.Event = field(default_factory=threading.Event, repr=False)
    _hand_events: list[Event] = field(default_factory=list, repr=False)
    last_seq: int = 0
    _corr_baseline: list[int] = field(default_factory=list, repr=False)
    _err_baseline: list[int] = field(default_factory=list, repr=False)
    _pending_persist: bool = field(default=False, repr=False)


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
        match = Match(bots, cfg, listeners=[self._make_listener(tid)])
        managed = ManagedTable(
            table_id=tid,
            bots=list(bots),
            config=cfg,
            match=match,
        )
        match.beat_gate = self._make_beat_gate(managed)
        self.tables[tid] = managed
        return managed

    def _make_beat_gate(self, managed: ManagedTable) -> Callable[[str], None]:
        """Pause/step barrier + interruptible action delay (F08 + F17).

        Hold points are ``post_deal`` and ``pre_turn`` so one Next = one visible
        beat (deal or action). ``post_action`` only applies auto-play delay.
        """

        def gate(kind: str) -> None:
            if kind in ("pre_turn", "post_deal"):
                while managed.paused and not managed._stop.is_set():
                    if managed._step.wait(timeout=0.05):
                        managed._step.clear()
                        return
                if managed._stop.is_set():
                    return
            if managed.paused:
                return
            if kind == "talk":
                if managed.match.action_delay_s > 0:
                    managed._stop.wait(managed.match.talk_pause_s)
                return
            if kind not in ("post_deal", "post_action"):
                return
            delay = managed.match.action_delay_s
            if delay <= 0:
                return
            managed._stop.wait(delay * (1.35 if kind == "post_deal" else 1.0))

        return gate

    def _make_listener(self, table_id: str) -> EventListener:
        def listener(event: Event) -> None:
            managed = self.tables[table_id]
            if isinstance(event, HandStarted):
                # Flush the previous hand so post-HandEnded mood events (tilt)
                # are included in the persisted history.
                if managed._pending_persist:
                    self._persist_hand(table_id, managed)
                    managed._pending_persist = False
                managed._hand_events = [event]
                managed._corr_baseline = [p.corrections for p in managed.match.result.players]
                managed._err_baseline = [p.errors for p in managed.match.result.players]
            else:
                managed._hand_events.append(event)
            managed.last_seq = self.bus.publish(event, table_id=table_id)
            if isinstance(event, HandEnded):
                managed.hands_played += 1
                managed._pending_persist = True

        return listener

    def _persist_hand(self, table_id: str, managed: ManagedTable) -> None:
        if not self.persist:
            return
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

    def _flush_persist(self, table_id: str) -> None:
        managed = self.tables[table_id]
        if managed._pending_persist:
            self._persist_hand(table_id, managed)
            managed._pending_persist = False

    def play_hands(self, table_id: str, num_hands: int) -> MatchResult:
        """Run ``num_hands`` synchronously (tests and one-shot jobs)."""
        managed = self.tables[table_id]
        result = managed.match.run(num_hands)
        self._flush_persist(table_id)
        return result

    def start(
        self,
        table_id: str,
        *,
        pause_s: float = 3.0,
        action_delay_s: float = 1.25,
        chatter: float | None = None,
    ) -> None:
        """Start a background thread that plays hands until :meth:`stop`.

        ``pause_s`` is the gap between hands. ``action_delay_s`` paces each
        betting action so spectators can follow (0 for tests / bulk runs).
        """
        managed = self.tables[table_id]
        if managed.running:
            raise RuntimeError(f"table {table_id} is already running")
        managed.pause_s = max(0.0, pause_s)
        managed.match.set_pacing(action_delay_s=action_delay_s, chatter=chatter)
        managed.paused = False
        managed._step.clear()
        managed._stop.clear()
        managed.running = True

        def loop() -> None:
            try:
                while not managed._stop.is_set():
                    # Between hands: same pause/step gate as mid-hand.
                    while managed.paused and not managed._stop.is_set():
                        if managed._step.wait(timeout=0.05):
                            managed._step.clear()
                            break
                    if managed._stop.is_set():
                        break
                    if not managed.match.play_hand():
                        break
                    if managed.paused:
                        continue
                    gap = managed.pause_s
                    if gap > 0 and not managed._stop.wait(gap):
                        pass
            finally:
                self._flush_persist(table_id)
                managed.running = False
                managed.paused = False

        managed._thread = threading.Thread(target=loop, name=f"table-{table_id}", daemon=True)
        managed._thread.start()

    def set_pacing(
        self,
        table_id: str,
        *,
        action_delay_s: float | None = None,
        pause_s: float | None = None,
        chatter: float | None = None,
    ) -> None:
        """Update spectator pacing on a live (or idle) table without restarting."""
        managed = self.tables[table_id]
        managed.match.set_pacing(action_delay_s=action_delay_s, chatter=chatter)
        if pause_s is not None:
            managed.pause_s = max(0.0, pause_s)

    def pause(self, table_id: str) -> None:
        """Freeze the table after the current beat; use :meth:`step` or :meth:`resume`."""
        managed = self.tables[table_id]
        if not managed.running:
            raise RuntimeError(f"table {table_id} is not running")
        managed.paused = True

    def resume(self, table_id: str) -> None:
        """Leave step mode and keep auto-playing."""
        managed = self.tables[table_id]
        managed.paused = False
        managed._step.set()

    def step(self, table_id: str) -> None:
        """Advance one deal/action while paused (no-op if already running free)."""
        managed = self.tables[table_id]
        if not managed.running:
            raise RuntimeError(f"table {table_id} is not running")
        if not managed.paused:
            managed.paused = True
        managed._step.set()

    def snapshot(self, table_id: str) -> dict[str, Any]:
        """Catch-up payload for WS reconnect: status + current-hand events."""
        managed = self.tables[table_id]
        state = managed.match.current_state
        status = self.status(table_id)
        viewer = self.human_seat(table_id)
        live: dict[str, Any] | None = None
        if state is not None:
            live = {
                "hand_number": state.hand_number,
                "street": state.street.label,
                "board": [str(c) for c in state.board],
                "pot": state.pot,
                "button": state.button,
                "to_act": state.to_act,
                "stacks": [p.stack for p in state.players],
                "street_bets": [p.street_bet for p in state.players],
                "folded": [p.folded for p in state.players],
                "all_in": [p.is_all_in for p in state.players],
                "dealt_in": [p.dealt_in for p in state.players],
                "hole_cards": [
                    [str(c) for c in p.hole_cards] if p.hole_cards else None for p in state.players
                ],
            }
            live = redact_live_holes(live, viewer)
        return {
            **status,
            "paused": managed.paused,
            "action_delay_s": managed.match.action_delay_s,
            "chatter": managed.match.chatter,
            "pause_s": managed.pause_s,
            "last_seq": managed.last_seq,
            "events": filter_event_dicts(managed._hand_events, viewer),
            "live": live,
        }

    def human_seat(self, table_id: str) -> int | None:
        """Return the human seat index, or ``None`` if the table is bots-only."""
        from backend.bots.human_bot import HumanBot

        managed = self.tables[table_id]
        for i, bot in enumerate(managed.bots):
            if isinstance(bot, HumanBot):
                return i
        return None

    def submit_human_action(
        self,
        table_id: str,
        action: str,
        amount: int = 0,
        *,
        table_talk: str | None = None,
    ) -> None:
        from backend.bots.human_bot import HumanBot

        managed = self.tables[table_id]
        human = next((b for b in managed.bots if isinstance(b, HumanBot)), None)
        if human is None:
            raise ValueError(f"table {table_id} has no human seat")
        human.submit(action, amount, table_talk=table_talk)

    def stop(self, table_id: str, *, join_timeout: float = 5.0) -> None:
        managed = self.tables[table_id]
        managed.paused = False
        managed._step.set()
        managed._stop.set()
        if managed._thread is not None:
            managed._thread.join(timeout=join_timeout)
        self._flush_persist(table_id)
        managed.running = False
        managed.paused = False
        managed._step.clear()

    def status(self, table_id: str) -> TableStatusDict:
        managed = self.tables[table_id]
        return {
            "table_id": managed.table_id,
            "running": managed.running,
            "paused": managed.paused,
            "hands_played": managed.hands_played,
            "players": [b.name for b in managed.bots],
            "stacks": list(managed.match.table.stacks),
            "blinds": [managed.config.small_blind, managed.config.big_blind],
        }

    def list_tables(self) -> list[TableStatusDict]:
        return [self.status(tid) for tid in self.tables]

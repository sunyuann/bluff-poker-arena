"""In-process pub/sub for game events.

One bus fans out to the WebSocket stream, the database, and any other
subscribers. Listeners may be sync callables; async fans use :meth:`subscribe_queue`.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.arena.serialize import event_to_dict
from backend.engine.events import Event

logger = logging.getLogger(__name__)

Listener = Callable[[Event, dict[str, Any]], None]


@dataclass
class EventBus:
    """Thread-safe fan-out of ``(event, meta)`` to sync listeners and asyncio queues."""

    _listeners: list[Listener] = field(default_factory=list)
    _queues: list[asyncio.Queue[dict[str, Any]]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _seq: int = 0

    def subscribe(self, listener: Listener) -> None:
        with self._lock:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def subscribe_queue(self) -> asyncio.Queue[dict[str, Any]]:
        """Return a queue that receives JSON-ready envelopes for WebSocket clients."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        with self._lock:
            self._queues.append(queue)
        return queue

    def unsubscribe_queue(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            if queue in self._queues:
                self._queues.remove(queue)

    def publish(self, event: Event, **meta: Any) -> int:
        """Publish ``event`` and return the monotonic ``seq`` stamped on ``meta``."""
        with self._lock:
            self._seq += 1
            seq = self._seq
            listeners = list(self._listeners)
            queues = list(self._queues)
        stamped = {**meta, "seq": seq}
        envelope = {"event": event_to_dict(event), "meta": stamped}
        for listener in listeners:
            try:
                listener(event, stamped)
            except Exception:
                logger.exception("event bus listener failed")
        for queue in queues:
            try:
                queue.put_nowait(envelope)
            except asyncio.QueueFull:
                # Drop oldest then retry once so a slow client cannot block the game.
                try:
                    queue.get_nowait()
                    queue.put_nowait(envelope)
                except Exception:
                    logger.warning("dropping event for saturated websocket queue")
        return seq

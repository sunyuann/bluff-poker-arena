"""A bot that waits for a human to submit an action over the API."""

from __future__ import annotations

import queue
import threading

from backend.bots.base import Bot, Decision
from backend.engine.actions import ActionType
from backend.engine.observation import PlayerObservation


class HumanBot(Bot):
    """Blocks in :meth:`decide` until :meth:`submit` provides a decision.

    Used for sit-and-play tables. The match runner publishes an
    ``AwaitingAction`` event before calling :meth:`decide`, so the frontend
    knows when to show the action bar.
    """

    def __init__(self, name: str = "You", *, timeout_s: float = 120.0) -> None:
        super().__init__(name)
        self.timeout_s = timeout_s
        self._inbox: queue.Queue[Decision] = queue.Queue()
        self._lock = threading.Lock()
        self.pending: PlayerObservation | None = None

    def decide(self, observation: PlayerObservation) -> Decision:
        with self._lock:
            self.pending = observation
            # Drop any stale submissions from a previous decision point.
            while True:
                try:
                    self._inbox.get_nowait()
                except queue.Empty:
                    break
        try:
            decision = self._inbox.get(timeout=self.timeout_s)
        except queue.Empty:
            fallback = observation.legal.safe_default()
            decision = Decision(
                fallback.type,
                fallback.amount,
                reasoning="(timed out — auto check/fold)",
            )
        finally:
            with self._lock:
                self.pending = None
        return decision

    def submit(
        self,
        action: ActionType | str,
        amount: int = 0,
        *,
        table_talk: str | None = None,
    ) -> None:
        """Queue a decision for the waiting :meth:`decide` call."""
        action_type = ActionType(action) if isinstance(action, str) else action
        decision = Decision(action_type, amount, reasoning="(human)", table_talk=table_talk)
        with self._lock:
            if self.pending is None:
                raise RuntimeError("it is not your turn")
            self._inbox.put(decision)

"""Shared application state (table manager, event bus, DB URL)."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.arena.event_bus import EventBus
from backend.arena.table_manager import TableManager


@dataclass
class AppState:
    bus: EventBus = field(default_factory=EventBus)
    manager: TableManager | None = None
    db_url: str = "sqlite://"

    def ensure_manager(self) -> TableManager:
        if self.manager is None:
            # Default in-memory SQLite for easy testing; production passes a file URL.
            self.manager = TableManager(self.bus, db_url=self.db_url, persist=True)
        return self.manager


STATE = AppState()

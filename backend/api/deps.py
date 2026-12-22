"""Shared application state (table manager, event bus, DB URL)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.arena.benchmark import RESULTS_PATH
from backend.arena.event_bus import EventBus
from backend.arena.table_manager import TableManager


@dataclass
class BenchmarkJob:
    """Background duplicate-benchmark run (one at a time)."""

    status: str = "idle"  # idle | running | done | error
    done: int = 0
    total: int = 0
    deals: int = 0
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


@dataclass
class AppState:
    bus: EventBus = field(default_factory=EventBus)
    manager: TableManager | None = None
    db_url: str = "sqlite://"
    benchmark: BenchmarkJob = field(default_factory=BenchmarkJob)
    benchmark_path: Path | None = RESULTS_PATH
    benchmark_report: dict[str, Any] | None = None

    def ensure_manager(self) -> TableManager:
        if self.manager is None:
            # Default in-memory SQLite for easy testing; production passes a file URL.
            self.manager = TableManager(self.bus, db_url=self.db_url, persist=True)
        return self.manager


STATE = AppState()

"""Database engine and session helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

_DEFAULT_PATH = Path("bluff.db")
_engine: Engine | None = None


def get_engine(url: str | None = None) -> Engine:
    """Return a shared SQLAlchemy engine (created once per process)."""
    global _engine
    if _engine is None:
        if url is None:
            url = f"sqlite:///{_DEFAULT_PATH.resolve()}"
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        # In-memory SQLite needs a static pool so every session shares one DB.
        kwargs: dict[str, Any] = {"connect_args": connect_args}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
        _engine = create_engine(url, **kwargs)
    return _engine


def init_db(url: str | None = None) -> None:
    """Create tables if they do not exist, and add any new SQLite columns."""
    engine = get_engine(url)
    SQLModel.metadata.create_all(engine)
    _migrate_sqlite_columns(engine)


def _migrate_sqlite_columns(engine: Engine) -> None:
    """``create_all`` does not ALTER existing tables; add Phase 5 columns if missing."""
    if engine.dialect.name != "sqlite":
        return
    additions = {
        "bot_stats": [
            ("vpip_opportunities", "INTEGER NOT NULL DEFAULT 0"),
            ("vpip_hands", "INTEGER NOT NULL DEFAULT 0"),
            ("pfr_opportunities", "INTEGER NOT NULL DEFAULT 0"),
            ("pfr_hands", "INTEGER NOT NULL DEFAULT 0"),
            ("aggressive_actions", "INTEGER NOT NULL DEFAULT 0"),
            ("bluff_actions", "INTEGER NOT NULL DEFAULT 0"),
            ("tilt_events", "INTEGER NOT NULL DEFAULT 0"),
        ]
    }
    with engine.begin() as conn:
        for table, columns in additions.items():
            existing = {
                row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            }
            for name, decl in columns:
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        _migrate_hands_seed_to_text(conn)


def _migrate_hands_seed_to_text(conn: Any) -> None:
    """Rebuild ``hands`` when ``seed`` is still INTEGER/REAL (overflow → float)."""
    info = conn.exec_driver_sql("PRAGMA table_info(hands)").fetchall()
    if not info:
        return
    seed_row = next((row for row in info if row[1] == "seed"), None)
    if seed_row is None:
        return
    col_type = (seed_row[2] or "").upper()
    if col_type == "TEXT":
        return
    conn.exec_driver_sql(
        """
        CREATE TABLE hands__seed_mig (
            id INTEGER PRIMARY KEY,
            table_id VARCHAR NOT NULL,
            hand_number INTEGER NOT NULL,
            seed TEXT,
            button INTEGER NOT NULL,
            small_blind INTEGER NOT NULL,
            big_blind INTEGER NOT NULL,
            players_json TEXT NOT NULL,
            stacks_start_json TEXT NOT NULL,
            stacks_end_json TEXT NOT NULL,
            net_json TEXT NOT NULL,
            events_json TEXT NOT NULL,
            created_at DATETIME NOT NULL
        )
        """
    )
    conn.exec_driver_sql(
        """
        INSERT INTO hands__seed_mig (
            id, table_id, hand_number, seed, button, small_blind, big_blind,
            players_json, stacks_start_json, stacks_end_json, net_json,
            events_json, created_at
        )
        SELECT
            id, table_id, hand_number,
            CASE
                WHEN seed IS NULL THEN NULL
                ELSE printf('%.0f', seed)
            END,
            button, small_blind, big_blind,
            players_json, stacks_start_json, stacks_end_json, net_json,
            events_json, created_at
        FROM hands
        """
    )
    conn.exec_driver_sql("DROP TABLE hands")
    conn.exec_driver_sql("ALTER TABLE hands__seed_mig RENAME TO hands")
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_hands_table_id ON hands (table_id)")
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_hands_hand_number ON hands (hand_number)")


def reset_engine() -> None:
    """Drop the cached engine (tests that use a fresh in-memory DB)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


@contextmanager
def get_session(url: str | None = None) -> Iterator[Session]:
    engine = get_engine(url)
    with Session(engine) as session:
        yield session

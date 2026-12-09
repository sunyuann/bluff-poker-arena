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
    """Create tables if they do not exist."""
    engine = get_engine(url)
    SQLModel.metadata.create_all(engine)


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

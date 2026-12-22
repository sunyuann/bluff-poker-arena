"""SQLModel tables for hands and leaderboard stats."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(UTC)


class HandRecord(SQLModel, table=True):
    """One completed hand, with its full spectator event stream as JSON."""

    __tablename__ = "hands"

    id: int | None = Field(default=None, primary_key=True)
    table_id: str = Field(index=True)
    hand_number: int = Field(index=True)
    # Stored as text: table seeds are 64-bit and can exceed SQLite's signed INTEGER.
    seed: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    button: int = 0
    small_blind: int = 50
    big_blind: int = 100
    players_json: str = Field(sa_column=Column(Text, nullable=False))
    stacks_start_json: str = Field(sa_column=Column(Text, nullable=False))
    stacks_end_json: str = Field(sa_column=Column(Text, nullable=False))
    net_json: str = Field(sa_column=Column(Text, nullable=False))
    events_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(default_factory=_utcnow)


class BotStat(SQLModel, table=True):
    """Aggregate stats per bot name (leaderboard)."""

    __tablename__ = "bot_stats"

    name: str = Field(primary_key=True)
    hands_played: int = 0
    hands_won: int = 0
    net_chips: int = 0
    corrections: int = 0
    errors: int = 0
    big_blind_sum: int = 0  # sum of BB sizes across hands, for bb/100
    vpip_opportunities: int = 0
    vpip_hands: int = 0
    pfr_opportunities: int = 0
    pfr_hands: int = 0
    aggressive_actions: int = 0
    bluff_actions: int = 0
    tilt_events: int = 0

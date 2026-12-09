"""Pydantic request/response models for the REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CreateTableRequest(BaseModel):
    bots: list[str] = Field(
        description="Bot type names, e.g. ['vince', 'margaret', 'kai']",
        min_length=2,
        max_length=10,
    )
    table_id: str | None = None
    starting_stack: int = 10_000
    small_blind: int = 50
    big_blind: int = 100
    seed: int = 0
    reset_stacks: bool = True


class PlayHandsRequest(BaseModel):
    hands: int = Field(default=10, ge=1, le=10_000)


class TournamentRequest(BaseModel):
    bots: list[str] = Field(min_length=2, max_length=10)
    starting_stack: int = 10_000
    small_blind: int = 50
    big_blind: int = 100
    seed: int = 0
    max_hands: int = 5_000
    tournament_id: str | None = None


class LeaderboardEntry(BaseModel):
    name: str
    hands_played: int
    hands_won: int
    net_chips: int
    bb_per_100: float
    corrections: int
    errors: int


class HandSummary(BaseModel):
    id: int
    table_id: str
    hand_number: int
    seed: str | None
    button: int
    small_blind: int
    big_blind: int
    players: list[str]
    stacks_start: list[int]
    stacks_end: list[int]
    net: list[int]
    created_at: datetime


class HandReplay(BaseModel):
    hand: HandSummary
    events: list[dict[str, Any]]


class TableStatus(BaseModel):
    table_id: str
    running: bool
    hands_played: int
    players: list[str]
    stacks: list[int]
    blinds: list[int]


class TournamentResponse(BaseModel):
    tournament_id: str
    hands_played: int
    final_stacks: list[int]
    standings: list[dict[str, Any]]
    eliminated: list[str]

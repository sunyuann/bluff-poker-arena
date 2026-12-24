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


class StartTableRequest(BaseModel):
    pause_s: float = Field(
        default=3.0,
        ge=0.0,
        le=60.0,
        description="Seconds between hands",
    )
    action_delay_s: float = Field(
        default=1.25,
        ge=0.0,
        le=10.0,
        description="Seconds after each betting action (spectator pacing)",
    )
    chatter: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="How often the animal cast banters, 0 (silent) to 1 (movie)",
    )


class PaceTableRequest(BaseModel):
    """Change spectator pacing on a running table without restarting."""

    pause_s: float | None = Field(default=None, ge=0.0, le=60.0)
    action_delay_s: float | None = Field(default=None, ge=0.0, le=10.0)
    chatter: float | None = Field(default=None, ge=0.0, le=1.0)


class TableSnapshot(BaseModel):
    """Catch-up state for WebSocket reconnects."""

    table_id: str
    running: bool
    paused: bool = False
    hands_played: int
    players: list[str]
    stacks: list[int]
    blinds: list[int]
    human_seat: int | None = None
    action_delay_s: float = 0.0
    chatter: float = 0.0
    pause_s: float = 0.0
    last_seq: int = 0
    events: list[dict[str, Any]] = Field(default_factory=list)
    live: dict[str, Any] | None = None


class SitAndPlayRequest(BaseModel):
    """Create a table with one human seat and 1-5 bot opponents."""

    bots: list[str] = Field(
        description="Opponent bot types",
        min_length=1,
        max_length=5,
    )
    human_name: str = Field(default="You", min_length=1, max_length=32)
    table_id: str | None = None
    starting_stack: int = 10_000
    small_blind: int = 50
    big_blind: int = 100
    seed: int = 0
    timeout_s: float = Field(default=120.0, ge=5.0, le=600.0)


class HumanActionRequest(BaseModel):
    action: str = Field(description="fold | check | call | bet | raise")
    amount: int = Field(default=0, ge=0, description="Raise-to total for bet/raise")
    table_talk: str | None = Field(default=None, max_length=200)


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
    vpip: float = 0.0
    pfr: float = 0.0
    bluff_frequency: float = 0.0
    tilt_events: int = 0


class TrainingPoint(BaseModel):
    iteration: int
    exploitability: float | None = None
    mean_positive_regret: float
    infosets: int


class TrainingMetrics(BaseModel):
    game: str
    metric: str
    points: list[TrainingPoint]


class PreflopBuckets(BaseModel):
    """Which Fox hand bucket each of the 169 starting-hand classes falls in."""

    buckets: int
    classes: dict[str, int]


class BenchmarkRunRequest(BaseModel):
    deals: int = Field(default=30, ge=2, le=400)
    bots: list[str] | None = Field(default=None, min_length=2, max_length=10)
    workers: int = Field(default=3, ge=1, le=8)
    seed: int = 1


class BenchmarkStatus(BaseModel):
    status: str
    done: int = 0
    total: int = 0
    deals: int = 0
    error: str | None = None
    report: dict[str, Any] | None = None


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
    paused: bool = False
    hands_played: int
    players: list[str]
    stacks: list[int]
    blinds: list[int]
    human_seat: int | None = None


class BotInfo(BaseModel):
    id: str
    name: str
    blurb: str


class TournamentResponse(BaseModel):
    tournament_id: str
    hands_played: int
    final_stacks: list[int]
    standings: list[dict[str, Any]]
    eliminated: list[str]

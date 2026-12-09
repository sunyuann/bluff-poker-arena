"""FastAPI application factory."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.api.deps import STATE, AppState
from backend.api.schemas import (
    CreateTableRequest,
    HandReplay,
    HandSummary,
    LeaderboardEntry,
    PlayHandsRequest,
    TableStatus,
    TournamentRequest,
    TournamentResponse,
)
from backend.arena.match import MatchConfig
from backend.arena.tournament import Tournament
from backend.bots.base import Bot
from backend.bots.registry import create_bot
from backend.storage.db import get_session, init_db, reset_engine
from backend.storage.models import HandRecord
from backend.storage.repository import HandRepository


def _bots_from_kinds(kinds: list[str], seed: int) -> list[Bot]:
    return [
        create_bot(kind, f"{kind.title()}-{i}", seed=seed * 100 + i) for i, kind in enumerate(kinds)
    ]


def _hand_summary(record: HandRecord) -> HandSummary:
    assert record.id is not None
    return HandSummary(
        id=record.id,
        table_id=record.table_id,
        hand_number=record.hand_number,
        seed=record.seed,
        button=record.button,
        small_blind=record.small_blind,
        big_blind=record.big_blind,
        players=json.loads(record.players_json),
        stacks_start=json.loads(record.stacks_start_json),
        stacks_end=json.loads(record.stacks_end_json),
        net=json.loads(record.net_json),
        created_at=record.created_at,
    )


def create_app(
    *,
    db_url: str = "sqlite:///bluff.db",
    state: AppState | None = None,
) -> FastAPI:
    """Build the Bluff API. Pass an in-memory ``db_url`` in tests."""
    app_state = state or STATE
    app_state.db_url = db_url
    reset_engine()
    init_db(db_url)
    app_state.manager = None  # rebuild against the new DB

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        app_state.ensure_manager()
        yield
        # Stop any background tables on shutdown.
        manager = app_state.ensure_manager()
        for table_id, managed in list(manager.tables.items()):
            if managed.running:
                manager.stop(table_id)

    app = FastAPI(title="Bluff", version="0.3.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.bluff = app_state

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/leaderboard", response_model=list[LeaderboardEntry])
    def leaderboard() -> list[LeaderboardEntry]:
        with get_session(app_state.db_url) as session:
            rows = HandRepository(session).leaderboard()
        return [LeaderboardEntry(**row) for row in rows]

    @app.get("/hands", response_model=list[HandSummary])
    def list_hands(
        table_id: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[HandSummary]:
        with get_session(app_state.db_url) as session:
            records = HandRepository(session).list_hands(
                table_id=table_id, limit=limit, offset=offset
            )
        return [_hand_summary(r) for r in records]

    @app.get("/hands/{hand_id}", response_model=HandReplay)
    def get_hand(hand_id: int) -> HandReplay:
        with get_session(app_state.db_url) as session:
            repo = HandRepository(session)
            record = repo.get_hand(hand_id)
            if record is None:
                raise HTTPException(404, f"hand {hand_id} not found")
            events = json.loads(record.events_json)
        return HandReplay(hand=_hand_summary(record), events=events)

    @app.get("/tables", response_model=list[TableStatus])
    def list_tables() -> list[TableStatus]:
        manager = app_state.ensure_manager()
        return [TableStatus(**row) for row in manager.list_tables()]

    @app.post("/tables", response_model=TableStatus)
    def create_table(body: CreateTableRequest) -> TableStatus:
        manager = app_state.ensure_manager()
        try:
            bots = _bots_from_kinds(body.bots, body.seed)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        cfg = MatchConfig(
            starting_stack=body.starting_stack,
            small_blind=body.small_blind,
            big_blind=body.big_blind,
            seed=body.seed,
            reset_stacks=body.reset_stacks,
        )
        try:
            managed = manager.create_table(bots, cfg, table_id=body.table_id)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return TableStatus(**manager.status(managed.table_id))

    @app.post("/tables/{table_id}/play", response_model=TableStatus)
    def play_hands(table_id: str, body: PlayHandsRequest) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        manager.play_hands(table_id, body.hands)
        return TableStatus(**manager.status(table_id))

    @app.post("/tables/{table_id}/start", response_model=TableStatus)
    def start_table(table_id: str) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        try:
            manager.start(table_id)
        except RuntimeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return TableStatus(**manager.status(table_id))

    @app.post("/tables/{table_id}/stop", response_model=TableStatus)
    def stop_table(table_id: str) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        manager.stop(table_id)
        return TableStatus(**manager.status(table_id))

    @app.post("/tournaments", response_model=TournamentResponse)
    def run_tournament(body: TournamentRequest) -> TournamentResponse:
        try:
            bots = _bots_from_kinds(body.bots, body.seed)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        cfg = MatchConfig(
            starting_stack=body.starting_stack,
            small_blind=body.small_blind,
            big_blind=body.big_blind,
            seed=body.seed,
            reset_stacks=False,
        )
        tid = body.tournament_id or "tournament"
        result = Tournament(bots, cfg, bus=app_state.bus, tournament_id=tid).run(body.max_hands)
        return TournamentResponse(
            tournament_id=tid,
            hands_played=result.hands_played,
            final_stacks=result.final_stacks,
            standings=[
                {
                    "name": p.name,
                    "net_chips": p.net_chips,
                    "hands_won": p.hands_won,
                    "bb_per_100": round(p.bb_per_100(result.hands_played, cfg.big_blind), 2),
                }
                for p in result.standings
            ],
            eliminated=result.eliminated,
        )

    @app.websocket("/ws/tables/{table_id}")
    async def table_stream(websocket: WebSocket, table_id: str) -> None:
        """Stream JSON envelopes ``{event, meta}`` for one table (or ``*`` for all)."""
        await websocket.accept()
        bus = app_state.bus
        queue = bus.subscribe_queue()
        try:
            while True:
                envelope = await queue.get()
                meta = envelope.get("meta") or {}
                if table_id != "*" and meta.get("table_id") != table_id:
                    continue
                await websocket.send_json(envelope)
        except WebSocketDisconnect:
            pass
        finally:
            bus.unsubscribe_queue(queue)

    return app


app = create_app()

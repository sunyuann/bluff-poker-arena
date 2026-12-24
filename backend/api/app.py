"""FastAPI application factory."""

from __future__ import annotations

import json
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.deps import STATE, AppState
from backend.api.schemas import (
    BenchmarkRunRequest,
    BenchmarkStatus,
    BotInfo,
    CreateTableRequest,
    HandReplay,
    HandSummary,
    HumanActionRequest,
    LeaderboardEntry,
    PaceTableRequest,
    PlayHandsRequest,
    PreflopBuckets,
    SitAndPlayRequest,
    StartTableRequest,
    TableSnapshot,
    TableStatus,
    TournamentRequest,
    TournamentResponse,
    TrainingMetrics,
)
from backend.arena.benchmark import DEFAULT_KINDS, load_report, run_benchmark, save_report
from backend.arena.match import MatchConfig
from backend.arena.tournament import Tournament
from backend.arena.visibility import filter_event_dicts
from backend.bots.base import Bot
from backend.bots.human_bot import HumanBot
from backend.bots.registry import BOT_TYPES, create_bot
from backend.cfr.abstraction import load_preflop_table
from backend.cfr.metrics import DEFAULT_METRICS_PATH, ensure_default_kuhn_metrics
from backend.cfr.showcase import default_showcase
from backend.storage.db import get_session, init_db, reset_engine
from backend.storage.models import HandRecord
from backend.storage.repository import HandRepository

# Animal cast — display names stick; type ids stay stable for the API.
_BOT_CAST: dict[str, tuple[str, str]] = {
    "vince": ("Bull", "Charges — steals pots, holds grudges."),
    "margaret": ("Owl", "Waits — ice nit, nuts or nothing."),
    "kai": ("Cat", "Tilts — purrs, then claws the felt."),
    "professor": ("Fox", "Mixes — CFR brain, quiet and smug."),
    "montecarlo": ("Beaver", "Grinds — sims equity, bets pot odds."),
    "rule": ("Eagle", "Textbook — TAG charts, zero drama."),
    "random": ("Raccoon", "Chaos — any legal action is a lifestyle."),
}


def _display_name(kind: str, index: int) -> str:
    label = _BOT_CAST.get(kind, (kind.title(), ""))[0]
    return f"{label}-{index}"


def _bots_from_kinds(kinds: list[str], seed: int) -> list[Bot]:
    return [
        create_bot(kind, _display_name(kind, i), seed=seed * 100 + i)
        for i, kind in enumerate(kinds)
    ]


def _coerce_seed(value: object) -> str | None:
    """Normalize DB seed (TEXT, int, or legacy float) to a string for the API."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return format(value, ".0f")
    return str(value)


def _hand_summary(record: HandRecord) -> HandSummary:
    assert record.id is not None
    return HandSummary(
        id=record.id,
        table_id=record.table_id,
        hand_number=record.hand_number,
        seed=_coerce_seed(record.seed),
        button=record.button,
        small_blind=record.small_blind,
        big_blind=record.big_blind,
        players=json.loads(record.players_json),
        stacks_start=json.loads(record.stacks_start_json),
        stacks_end=json.loads(record.stacks_end_json),
        net=json.loads(record.net_json),
        created_at=record.created_at,
    )


def _table_status(manager: object, table_id: str) -> TableStatus:
    from backend.arena.table_manager import TableManager

    assert isinstance(manager, TableManager)
    row = manager.status(table_id)
    return TableStatus(**row, human_seat=manager.human_seat(table_id))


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

    app = FastAPI(title="Bluff", version="0.5.0", lifespan=lifespan)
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

    @app.get("/bots", response_model=list[BotInfo])
    def list_bots() -> list[BotInfo]:
        return [
            BotInfo(
                id=kind,
                name=_BOT_CAST.get(kind, (kind.title(), ""))[0],
                blurb=_BOT_CAST.get(kind, ("", ""))[1],
            )
            for kind in sorted(BOT_TYPES)
        ]

    @app.get("/leaderboard", response_model=list[LeaderboardEntry])
    def leaderboard() -> list[LeaderboardEntry]:
        with get_session(app_state.db_url) as session:
            rows = HandRepository(session).leaderboard()
        return [LeaderboardEntry(**row) for row in rows]

    @app.get("/cfr/training-metrics", response_model=TrainingMetrics)
    def cfr_training_metrics() -> TrainingMetrics:
        """Kuhn exploitability curve (generated on first request if missing)."""
        payload = ensure_default_kuhn_metrics(DEFAULT_METRICS_PATH)
        return TrainingMetrics(**payload)

    @app.get("/cfr/preflop-buckets", response_model=PreflopBuckets)
    def cfr_preflop_buckets() -> PreflopBuckets:
        """Fox's preflop hand buckets (for painting the 13x13 strategy heat map)."""
        table = load_preflop_table()
        return PreflopBuckets(buckets=max(table.values()) + 1, classes=table)

    @app.get("/cfr/showcase")
    def cfr_showcase() -> dict[str, Any]:
        """Fox's blueprint at two preflop spots plus a traced river re-solve."""
        return default_showcase()

    @app.get("/benchmark", response_model=BenchmarkStatus)
    def benchmark_status() -> BenchmarkStatus:
        job = app_state.benchmark
        report = (
            load_report(app_state.benchmark_path)
            if app_state.benchmark_path is not None and job.status != "running"
            else app_state.benchmark_report
        )
        if report is not None:
            app_state.benchmark_report = report
        status = job.status
        if status == "idle" and report is not None:
            status = "done"
        return BenchmarkStatus(
            status=status,
            done=job.done,
            total=job.total,
            deals=job.deals,
            error=job.error,
            report=report,
        )

    @app.post("/benchmark/run", response_model=BenchmarkStatus)
    def benchmark_run(body: BenchmarkRunRequest) -> BenchmarkStatus:
        """Start a background duplicate-deal round robin (one run at a time)."""
        job = app_state.benchmark
        kinds = body.bots or list(DEFAULT_KINDS)
        unknown = [k for k in kinds if k not in BOT_TYPES]
        if unknown:
            raise HTTPException(400, f"unknown bot types: {', '.join(unknown)}")
        if len(set(kinds)) != len(kinds):
            raise HTTPException(400, "bots must be distinct")
        with job.lock:
            if job.status == "running":
                raise HTTPException(409, "a benchmark is already running")
            job.status = "running"
            job.done = 0
            job.total = len(kinds) * (len(kinds) - 1) // 2
            job.deals = body.deals
            job.error = None

        def work() -> None:
            try:
                report = run_benchmark(
                    kinds,
                    deals=body.deals,
                    seed=body.seed,
                    workers=body.workers,
                    on_progress=lambda done, _total: setattr(job, "done", done),
                )
                if app_state.benchmark_path is not None:
                    save_report(report, app_state.benchmark_path)
                app_state.benchmark_report = report.to_json()
                job.status = "done"
            except Exception as exc:  # surfaced to the UI, never crashes the API
                job.error = str(exc)
                job.status = "error"

        threading.Thread(target=work, name="benchmark", daemon=True).start()
        return BenchmarkStatus(
            status="running", done=0, total=job.total, deals=job.deals, report=None
        )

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
        return [_table_status(manager, tid) for tid in manager.tables]

    @app.get("/tables/{table_id}", response_model=TableStatus)
    def get_table(table_id: str) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        return _table_status(manager, table_id)

    @app.get("/tables/{table_id}/snapshot", response_model=TableSnapshot)
    def get_table_snapshot(table_id: str) -> TableSnapshot:
        """Current hand events + live engine fields for WS reconnect catch-up."""
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        payload = manager.snapshot(table_id)
        return TableSnapshot(**payload, human_seat=manager.human_seat(table_id))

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
            equity_samples=320,
            track_ranges=True,
        )
        try:
            managed = manager.create_table(bots, cfg, table_id=body.table_id)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return _table_status(manager, managed.table_id)

    @app.post("/tables/sit", response_model=TableStatus)
    def sit_and_play(body: SitAndPlayRequest) -> TableStatus:
        """Seat a human at seat 0 against the chosen bots and start the table."""
        manager = app_state.ensure_manager()
        try:
            opponents = [
                create_bot(kind, _display_name(kind, i + 1), seed=body.seed * 100 + i + 1)
                for i, kind in enumerate(body.bots)
            ]
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        human = HumanBot(body.human_name, timeout_s=body.timeout_s)
        cfg = MatchConfig(
            starting_stack=body.starting_stack,
            small_blind=body.small_blind,
            big_blind=body.big_blind,
            seed=body.seed,
            reset_stacks=True,
            # Sit-and-play: no TV equity race (privacy + less CPU on human turns).
            equity_samples=0,
            # Ranges come from public actions only, so they are safe for the human.
            track_ranges=True,
        )
        try:
            managed = manager.create_table([human, *opponents], cfg, table_id=body.table_id)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        # Client connects the WebSocket, then POSTs /start.
        return _table_status(manager, managed.table_id)

    @app.post("/tables/{table_id}/action", response_model=dict[str, str])
    def human_action(table_id: str, body: HumanActionRequest) -> dict[str, str]:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        try:
            manager.submit_human_action(
                table_id, body.action, body.amount, table_talk=body.table_talk
            )
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"status": "ok"}

    @app.post("/tables/{table_id}/play", response_model=TableStatus)
    def play_hands(table_id: str, body: PlayHandsRequest) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        manager.play_hands(table_id, body.hands)
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/start", response_model=TableStatus)
    def start_table(table_id: str, body: StartTableRequest | None = None) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        req = body or StartTableRequest()
        try:
            manager.start(
                table_id,
                pause_s=req.pause_s,
                action_delay_s=req.action_delay_s,
                chatter=req.chatter,
            )
        except RuntimeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/stop", response_model=TableStatus)
    def stop_table(table_id: str) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        manager.stop(table_id)
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/pace", response_model=TableStatus)
    def pace_table(table_id: str, body: PaceTableRequest) -> TableStatus:
        """Adjust Slow/Normal/Fast pacing while the table keeps running."""
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        if body.action_delay_s is None and body.pause_s is None and body.chatter is None:
            raise HTTPException(400, "provide action_delay_s, pause_s and/or chatter")
        manager.set_pacing(
            table_id,
            action_delay_s=body.action_delay_s,
            pause_s=body.pause_s,
            chatter=body.chatter,
        )
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/pause", response_model=TableStatus)
    def pause_table(table_id: str) -> TableStatus:
        """Freeze after the current beat; use /step or /resume to continue."""
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        try:
            manager.pause(table_id)
        except RuntimeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/resume", response_model=TableStatus)
    def resume_table(table_id: str) -> TableStatus:
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        manager.resume(table_id)
        return _table_status(manager, table_id)

    @app.post("/tables/{table_id}/step", response_model=TableStatus)
    def step_table(table_id: str) -> TableStatus:
        """Advance one deal or action (enters pause mode if needed)."""
        manager = app_state.ensure_manager()
        if table_id not in manager.tables:
            raise HTTPException(404, f"table {table_id} not found")
        try:
            manager.step(table_id)
        except RuntimeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return _table_status(manager, table_id)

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
        manager = app_state.ensure_manager()
        queue = bus.subscribe_queue()
        try:
            while True:
                envelope = await queue.get()
                meta = envelope.get("meta") or {}
                if table_id != "*" and meta.get("table_id") != table_id:
                    continue
                # Sit tables: filter to the human seat's visible feed.
                viewer: int | None = None
                tid = meta.get("table_id")
                if isinstance(tid, str) and tid in manager.tables:
                    viewer = manager.human_seat(tid)
                if viewer is not None:
                    filtered = filter_event_dicts([envelope["event"]], viewer)
                    if not filtered:
                        continue
                    envelope = {**envelope, "event": filtered[0]}
                await websocket.send_json(envelope)
        except WebSocketDisconnect:
            pass
        finally:
            bus.unsubscribe_queue(queue)

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()

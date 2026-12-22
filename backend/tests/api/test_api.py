"""REST + WebSocket API tests."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import AppState
from backend.bots.human_bot import HumanBot
from backend.storage.db import reset_engine


@pytest.fixture
def client() -> Iterator[TestClient]:
    reset_engine()
    state = AppState(db_url="sqlite://")
    app = create_app(db_url="sqlite://", state=state)
    with TestClient(app) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_create_play_leaderboard_and_replay(client: TestClient) -> None:
    created = client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "api-1", "seed": 7, "starting_stack": 1000},
    )
    assert created.status_code == 200
    body = created.json()
    assert body["table_id"] == "api-1"
    assert body["players"] == ["Eagle-0", "Raccoon-1"]
    assert body["human_seat"] is None

    played = client.post("/tables/api-1/play", json={"hands": 20})
    assert played.status_code == 200
    assert played.json()["hands_played"] == 20

    board = client.get("/leaderboard").json()
    assert len(board) == 2
    assert {row["name"] for row in board} == {"Eagle-0", "Raccoon-1"}
    assert "vpip" in board[0]
    assert "pfr" in board[0]
    assert "bluff_frequency" in board[0]
    assert "tilt_events" in board[0]
    assert 0.0 <= board[0]["vpip"] <= 100.0

    metrics = client.get("/cfr/training-metrics").json()
    assert metrics["game"] == "kuhn"
    assert len(metrics["points"]) >= 2
    assert metrics["points"][0]["exploitability"] is not None

    hands = client.get("/hands", params={"table_id": "api-1"}).json()
    assert len(hands) == 20
    hand_id = hands[0]["id"]
    replay = client.get(f"/hands/{hand_id}").json()
    assert replay["hand"]["id"] == hand_id
    assert replay["events"][0]["kind"] == "hand_started"
    assert any(e["kind"] == "hand_ended" for e in replay["events"])


def test_tournament_endpoint(client: TestClient) -> None:
    response = client.post(
        "/tournaments",
        json={
            "bots": ["random", "random"],
            "starting_stack": 400,
            "seed": 3,
            "max_hands": 200,
            "tournament_id": "cup",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tournament_id"] == "cup"
    assert body["hands_played"] >= 1
    assert len(body["final_stacks"]) == 2


def test_unknown_bot_rejected(client: TestClient) -> None:
    response = client.post("/tables", json={"bots": ["nope", "rule"]})
    assert response.status_code == 400


def test_list_bots(client: TestClient) -> None:
    bots = client.get("/bots").json()
    ids = {b["id"] for b in bots}
    assert "rule" in ids
    assert "professor" in ids


def test_sit_and_play_action(client: TestClient) -> None:
    created = client.post(
        "/tables/sit",
        json={
            "bots": ["rule"],
            "human_name": "Hero",
            "table_id": "human-1",
            "seed": 9,
            "starting_stack": 500,
            "timeout_s": 30,
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["human_seat"] == 0
    assert body["players"][0] == "Hero"
    assert body["running"] is False

    # Drive the human seat from a helper thread while the table runs.
    state: AppState = client.app.state.bluff  # type: ignore[attr-defined]
    manager = state.ensure_manager()
    assert manager.tables["human-1"].config.equity_samples == 0
    human = next(b for b in manager.tables["human-1"].bots if isinstance(b, HumanBot))

    def auto_act() -> None:
        deadline = time.time() + 10
        while time.time() < deadline:
            if human.pending is not None:
                obs = human.pending
                if obs.legal.can_check:
                    action = "check"
                elif obs.legal.can_call:
                    action = "call"
                else:
                    action = "fold"
                resp = client.post(
                    "/tables/human-1/action",
                    json={"action": action, "amount": 0},
                )
                assert resp.status_code == 200
                if manager.tables["human-1"].hands_played >= 1:
                    break
            time.sleep(0.02)

    helper = threading.Thread(target=auto_act, daemon=True)
    helper.start()
    started = client.post("/tables/human-1/start", json={"pause_s": 0.05, "action_delay_s": 0.0})
    assert started.status_code == 200

    deadline = time.time() + 10
    while manager.tables["human-1"].hands_played < 1 and time.time() < deadline:
        time.sleep(0.05)
    client.post("/tables/human-1/stop")
    helper.join(timeout=2)
    assert manager.tables["human-1"].hands_played >= 1


def test_pause_step_resume(client: TestClient) -> None:
    client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "step-1", "seed": 2, "starting_stack": 800},
    )
    started = client.post(
        "/tables/step-1/start",
        json={"pause_s": 0.5, "action_delay_s": 0.3},
    )
    assert started.status_code == 200
    assert started.json()["paused"] is False

    paused = client.post("/tables/step-1/pause")
    assert paused.status_code == 200
    assert paused.json()["paused"] is True

    stepped = client.post("/tables/step-1/step")
    assert stepped.status_code == 200
    assert stepped.json()["paused"] is True

    resumed = client.post("/tables/step-1/resume")
    assert resumed.status_code == 200
    assert resumed.json()["paused"] is False

    client.post("/tables/step-1/stop")
    assert client.post("/tables/step-1/pause").status_code == 400


def test_sit_snapshot_hides_opponent_holes(client: TestClient) -> None:
    created = client.post(
        "/tables/sit",
        json={
            "bots": ["rule"],
            "human_name": "Hero",
            "table_id": "priv-1",
            "seed": 3,
            "starting_stack": 500,
            "timeout_s": 30,
        },
    )
    assert created.status_code == 200
    state: AppState = client.app.state.bluff  # type: ignore[attr-defined]
    manager = state.ensure_manager()
    human = next(b for b in manager.tables["priv-1"].bots if isinstance(b, HumanBot))

    def auto_act() -> None:
        deadline = time.time() + 8
        while time.time() < deadline:
            if human.pending is not None:
                obs = human.pending
                if obs.legal.can_check:
                    action = "check"
                elif obs.legal.can_call:
                    action = "call"
                else:
                    action = "fold"
                client.post("/tables/priv-1/action", json={"action": action, "amount": 0})
                break
            time.sleep(0.02)

    helper = threading.Thread(target=auto_act, daemon=True)
    helper.start()
    client.post("/tables/priv-1/start", json={"pause_s": 0.05, "action_delay_s": 0.0})

    deadline = time.time() + 8
    snap = None
    while time.time() < deadline:
        body = client.get("/tables/priv-1/snapshot").json()
        if body.get("live") and any(body["live"].get("hole_cards") or []):
            snap = body
            break
        time.sleep(0.05)

    client.post("/tables/priv-1/stop")
    helper.join(timeout=2)
    assert snap is not None
    holes = snap["live"]["hole_cards"]
    assert holes[0] is not None
    assert len(holes[0]) == 2
    assert all(h is None for h in holes[1:])
    assert "last_seq" in snap
    assert snap["last_seq"] >= 1
    assert not any(e["kind"] == "street_equities" for e in snap["events"])
    assert not any(e["kind"] == "hole_cards_dealt" and e.get("seat") != 0 for e in snap["events"])


def test_preflop_buckets_endpoint(client: TestClient) -> None:
    body = client.get("/cfr/preflop-buckets").json()
    assert body["buckets"] == 10
    assert len(body["classes"]) == 169
    assert body["classes"]["AA"] > body["classes"]["72o"]


def test_cfr_showcase_endpoint(client: TestClient) -> None:
    body = client.get("/cfr/showcase").json()
    assert body["infosets"] > 0
    assert [s["key"] for s in body["spots"]] == ["sb_open", "bb_vs_pot"]
    sb_open = body["spots"][0]["heat"]
    assert len(sb_open) == body["preflop_buckets"]
    # Fox folds its weakest bucket more often than its strongest from the SB.
    assert sb_open[0][0] > sb_open[-1][0]
    trace = body["river"]["trace"]
    assert trace[0]["iteration"] == 1
    assert trace[-1]["exploit_pct"] < trace[0]["exploit_pct"] / 10


def test_benchmark_endpoints(tmp_path) -> None:  # type: ignore[no-untyped-def]
    reset_engine()
    state = AppState(db_url="sqlite://")
    state.benchmark_path = tmp_path / "bench.json"
    app = create_app(db_url="sqlite://", state=state)
    with TestClient(app) as test_client:
        idle = test_client.get("/benchmark").json()
        assert idle["status"] == "idle"
        assert idle["report"] is None

        bad = test_client.post("/benchmark/run", json={"bots": ["rule", "nope"], "deals": 2})
        assert bad.status_code == 400

        started = test_client.post(
            "/benchmark/run",
            json={"bots": ["random", "rule"], "deals": 4, "workers": 1},
        )
        assert started.status_code == 200
        assert started.json()["total"] == 1

        deadline = time.time() + 30
        body = test_client.get("/benchmark").json()
        while body["status"] == "running" and time.time() < deadline:
            time.sleep(0.1)
            body = test_client.get("/benchmark").json()
        assert body["status"] == "done"
        assert body["report"]["deals"] == 4
        assert set(body["report"]["ratings"]) == {"random", "rule"}
        assert (tmp_path / "bench.json").exists()


def test_hands_seed_is_string(client: TestClient) -> None:
    client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "seed-1", "seed": 99, "starting_stack": 800},
    )
    client.post("/tables/seed-1/play", json={"hands": 2})
    hands = client.get("/hands", params={"table_id": "seed-1"}).json()
    assert hands
    assert isinstance(hands[0]["seed"], str)


def test_snapshot_and_live_pace(client: TestClient) -> None:
    created = client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "snap-1", "seed": 4, "starting_stack": 800},
    )
    assert created.status_code == 200

    snap = client.get("/tables/snap-1/snapshot")
    assert snap.status_code == 200
    body = snap.json()
    assert body["table_id"] == "snap-1"
    assert body["players"] == ["Eagle-0", "Raccoon-1"]
    assert body["events"] == []
    assert body["live"] is None

    client.post("/tables/snap-1/play", json={"hands": 1})
    after = client.get("/tables/snap-1/snapshot").json()
    assert after["hands_played"] == 1
    assert after["events"]
    assert after["events"][0]["kind"] == "hand_started"
    assert any(e["kind"] == "player_to_act" for e in after["events"])
    assert any(e["kind"] == "hand_ended" for e in after["events"])

    paced = client.post(
        "/tables/snap-1/pace",
        json={"action_delay_s": 0.4, "pause_s": 2.5},
    )
    assert paced.status_code == 200
    state: AppState = client.app.state.bluff  # type: ignore[attr-defined]
    managed = state.ensure_manager().tables["snap-1"]
    assert managed.match.action_delay_s == 0.4
    assert managed.pause_s == 2.5

    missing = client.get("/tables/nope/snapshot")
    assert missing.status_code == 404


def test_websocket_receives_events(client: TestClient) -> None:
    client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "ws-1", "seed": 1, "starting_stack": 800},
    )
    with client.websocket_connect("/ws/tables/ws-1") as websocket:
        client.post("/tables/ws-1/play", json={"hands": 2})
        kinds = []
        for _ in range(200):
            message = websocket.receive_json()
            assert message["meta"]["table_id"] == "ws-1"
            assert isinstance(message["meta"].get("seq"), int)
            kinds.append(message["event"]["kind"])
            if kinds.count("hand_ended") >= 2:
                break
        assert "hand_started" in kinds
        assert kinds.count("hand_ended") >= 2

"""REST + WebSocket API tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import AppState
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
    assert body["players"] == ["Rule-0", "Random-1"]

    played = client.post("/tables/api-1/play", json={"hands": 20})
    assert played.status_code == 200
    assert played.json()["hands_played"] == 20

    board = client.get("/leaderboard").json()
    assert len(board) == 2
    assert {row["name"] for row in board} == {"Rule-0", "Random-1"}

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


def test_websocket_receives_events(client: TestClient) -> None:
    client.post(
        "/tables",
        json={"bots": ["rule", "random"], "table_id": "ws-1", "seed": 1, "starting_stack": 800},
    )
    with client.websocket_connect("/ws/tables/ws-1") as websocket:
        client.post("/tables/ws-1/play", json={"hands": 2})
        # Drain until we see a hand_ended for this table.
        kinds = []
        for _ in range(200):
            message = websocket.receive_json()
            assert message["meta"]["table_id"] == "ws-1"
            kinds.append(message["event"]["kind"])
            if kinds.count("hand_ended") >= 2:
                break
        assert "hand_started" in kinds
        assert kinds.count("hand_ended") >= 2

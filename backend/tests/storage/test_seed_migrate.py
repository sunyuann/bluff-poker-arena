"""hands.seed TEXT migration + HandSummary coerce."""

from __future__ import annotations

from backend.api.app import _coerce_seed
from backend.storage.db import get_engine, init_db, reset_engine


def test_coerce_seed_handles_legacy_float() -> None:
    assert _coerce_seed(None) is None
    assert _coerce_seed("42") == "42"
    assert _coerce_seed(7) == "7"
    assert _coerce_seed(42.0) == "42"
    big = _coerce_seed(1.1e19)
    assert big is not None
    assert big.isdigit()


def test_hands_seed_column_is_text_after_migrate() -> None:
    reset_engine()
    url = "sqlite://"
    engine = get_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            CREATE TABLE hands (
                id INTEGER PRIMARY KEY,
                table_id VARCHAR NOT NULL,
                hand_number INTEGER NOT NULL,
                seed INTEGER,
                button INTEGER NOT NULL DEFAULT 0,
                small_blind INTEGER NOT NULL DEFAULT 50,
                big_blind INTEGER NOT NULL DEFAULT 100,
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
            INSERT INTO hands (
                table_id, hand_number, seed, button, small_blind, big_blind,
                players_json, stacks_start_json, stacks_end_json, net_json,
                events_json, created_at
            ) VALUES (
                't', 1, 42, 0, 50, 100,
                '[]', '[]', '[]', '[]',
                '[]', '2024-01-01T00:00:00'
            )
            """
        )
    init_db(url)
    with engine.begin() as conn:
        info = conn.exec_driver_sql("PRAGMA table_info(hands)").fetchall()
        seed_type = next(row[2] for row in info if row[1] == "seed")
        assert seed_type.upper() == "TEXT"
        row = conn.exec_driver_sql("SELECT seed FROM hands").fetchone()
        assert row is not None
        assert row[0] == "42"
    reset_engine()

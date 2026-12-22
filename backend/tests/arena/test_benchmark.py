"""Duplicate-deal benchmark, confidence intervals and Elo."""

from __future__ import annotations

import pytest

from backend.arena.benchmark import (
    Matchup,
    duplicate_match,
    elo_ratings,
    load_report,
    run_benchmark,
    save_report,
)


def test_mirror_match_is_exactly_zero() -> None:
    """Same bot on both sides + duplicate deals => luck cancels completely."""
    result = duplicate_match("rule", "rule", 12, seed=3)
    assert result.deals == 12
    assert result.bb_per_100 == 0.0
    assert result.ci95 == 0.0
    assert result.ties == 12


def test_duplicate_is_deterministic() -> None:
    a = duplicate_match("rule", "random", 10, seed=5)
    b = duplicate_match("rule", "random", 10, seed=5)
    assert a.pair_bb == b.pair_bb


def test_matchup_statistics() -> None:
    m = Matchup("x", "y", 4, [1.0, 3.0, -1.0, 1.0]).finish()
    assert m.bb_per_100 == pytest.approx(100.0)
    assert m.wins == 3
    assert m.losses == 1
    assert m.ties == 0
    assert m.ci95 > 0


def test_elo_orders_a_dominant_bot_first() -> None:
    dominant = Matchup("strong", "weak", 40, [2.0] * 40).finish()
    middling = Matchup("strong", "mid", 40, [1.0] * 30 + [-1.0] * 10).finish()
    mid_weak = Matchup("mid", "weak", 40, [1.0] * 30 + [-1.0] * 10).finish()
    ratings = elo_ratings(
        ["strong", "mid", "weak"], [dominant, middling, mid_weak], bootstrap=20, seed=1
    )
    assert ratings["strong"]["elo"] > ratings["mid"]["elo"] > ratings["weak"]["elo"]
    for row in ratings.values():
        assert row["lo"] <= row["elo"] <= row["hi"]
    mean = sum(r["elo"] for r in ratings.values()) / 3
    assert mean == pytest.approx(1500.0, abs=2.0)


def test_elo_follows_chips_not_deal_count() -> None:
    """A nit that loses 8 small pots but wins 2 big ones is the better player."""
    nit_vs_maniac = Matchup("nit", "maniac", 10, [-1.0] * 8 + [20.0] * 2).finish()
    assert nit_vs_maniac.losses > nit_vs_maniac.wins
    assert nit_vs_maniac.bb_per_100 > 0
    ratings = elo_ratings(["nit", "maniac"], [nit_vs_maniac], bootstrap=10, seed=0)
    assert ratings["nit"]["elo"] > ratings["maniac"]["elo"]


def test_run_benchmark_report_roundtrip(tmp_path) -> None:  # type: ignore[no-untyped-def]
    progress: list[tuple[int, int]] = []
    report = run_benchmark(
        ["random", "rule", "montecarlo"],
        deals=6,
        seed=2,
        on_progress=lambda d, t: progress.append((d, t)),
    )
    assert progress[-1] == (3, 3)
    assert len(report.matchups) == 3
    assert set(report.ratings) == {"random", "rule", "montecarlo"}
    assert set(report.worst_matchup) == {"random", "rule", "montecarlo"}
    path = tmp_path / "bench.json"
    save_report(report, path)
    loaded = load_report(path)
    assert loaded is not None
    assert loaded["deals"] == 6
    assert load_report(tmp_path / "missing.json") is None


def test_needs_two_bots() -> None:
    with pytest.raises(ValueError, match="two bots"):
        run_benchmark(["rule"], deals=2)

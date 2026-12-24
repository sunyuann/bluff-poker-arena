"""Tests for the table-talk director (in-character banter for live tables)."""

from __future__ import annotations

import itertools

from backend.arena.director import BULL, EAGLE, GENERIC, OWL, Director, voice_for
from backend.arena.match import Match, MatchConfig
from backend.arena.serialize import event_from_dict, event_to_dict
from backend.bots.registry import create_bot
from backend.engine.actions import ActionType
from backend.engine.events import TableTalk

MOODS = {"calm", "happy", "mad", "smug", "sad", "thinking"}


def _all_lines(voice: object) -> set[str]:
    return {line for pool in voice.lines.values() for line in pool}  # type: ignore[attr-defined]


def test_voice_matches_character_name() -> None:
    assert voice_for("Bull-0") is BULL
    assert voice_for("vince") is BULL
    assert voice_for("Owl-3") is OWL
    assert voice_for("Eagle-1") is EAGLE
    assert voice_for("professor_static").lines is voice_for("Fox-2").lines
    assert voice_for("Mystery-9") is GENERIC


def test_labels_match_the_ui_names() -> None:
    d = Director(["Bull-0", "Owl-1", "Bull-2", "You"], humans={3})
    assert [d.label(s) for s in range(4)] == ["Bull 1", "Owl", "Bull 2", "human"]


def test_silent_when_chatter_is_zero() -> None:
    d = Director(["Bull-0", "Owl-1"], chatter=0.0)
    for _ in range(50):
        assert d.before_action(0, ActionType.RAISE, all_in=True, aggressor=1) is None
        assert d.hand_over([5000, -5000], 100) == []


def test_all_in_always_gets_a_line_from_a_loud_character() -> None:
    d = Director(["Bull-0", "Owl-1"], chatter=1.0, seed=3)
    line = d.before_action(0, ActionType.RAISE, all_in=True, aggressor=None)
    assert isinstance(line, TableTalk)
    assert line.seat == 0
    assert line.mood == "smug"


def test_fold_to_a_bet_talks_to_the_bettor_by_name() -> None:
    lines = []
    for seed in range(40):
        d = Director(["Bull-0", "Owl-1"], chatter=1.0, seed=seed)
        line = d.before_action(0, ActionType.FOLD, all_in=False, aggressor=1)
        if line is not None:
            lines.append(line)
    assert lines, "Bull should grumble when folding to a bet"
    for line in lines:
        assert line.to == 1
        assert "Owl" in line.text
        assert "{to}" not in line.text
        assert line.mood == "mad"  # Bull gets angry when he folds


def test_never_speaks_for_the_human() -> None:
    d = Director(["You", "Bull-1"], humans={0}, chatter=1.0)
    for _ in range(50):
        assert d.before_action(0, ActionType.RAISE, all_in=True, aggressor=1) is None
        for line in d.reactions(1, ActionType.RAISE, all_in=True, facing_bet=True, live=[0, 1]):
            assert line.seat != 0


def test_reactions_can_become_a_conversation() -> None:
    exchanges = []
    for seed in range(200):
        d = Director(["Bull-0", "Cat-1"], chatter=1.0, seed=seed)
        out = d.reactions(0, ActionType.RAISE, all_in=True, facing_bet=False, live=[0, 1])
        if len(out) == 2:
            exchanges.append(out)
    assert exchanges, "a jab should sometimes get a retort"
    jab, retort = exchanges[0]
    assert (jab.seat, jab.to) == (1, 0)
    assert (retort.seat, retort.to) == (0, 1)


def test_no_line_repeats_back_to_back_for_a_seat() -> None:
    d = Director(["Bull-0", "Owl-1"], chatter=1.0, seed=1)
    spoken = [
        line.text
        for _ in range(60)
        if (line := d.before_action(0, ActionType.RAISE, all_in=True, aggressor=None))
    ]
    assert len(spoken) > 20
    assert all(a != b for a, b in itertools.pairwise(spoken))


def test_the_scene_breathes_after_a_line() -> None:
    """Right after someone speaks, ordinary moves rarely get a line too."""
    fresh = after = 0
    for seed in range(300):
        d = Director(["Bull-0", "Cat-1"], chatter=1.0, seed=seed)
        fresh += d.before_action(0, ActionType.CALL, all_in=False, aggressor=1) is not None
        d = Director(["Bull-0", "Cat-1"], chatter=1.0, seed=seed)
        assert d.before_action(1, ActionType.RAISE, all_in=True, aggressor=None) is not None
        after += d.before_action(0, ActionType.CALL, all_in=False, aggressor=1) is not None
    assert after < fresh * 0.6


def test_big_pot_winner_gloats_and_loser_answers() -> None:
    gloats = 0
    grumbles = 0
    for seed in range(60):
        d = Director(["Bull-0", "Owl-1"], chatter=1.0, seed=seed)
        for line in d.hand_over([4000, -4000], 100):  # a 40 BB pot
            if line.seat == 0:
                gloats += 1
                assert line.mood == "happy"
            else:
                grumbles += 1
                assert line.to == 0
    assert gloats > 30
    assert grumbles > 15


def test_table_talk_round_trips_with_target_and_mood() -> None:
    event = TableTalk(seat=2, text="Back at you, Owl!", to=1, mood="smug")
    assert event_from_dict(event_to_dict(event)) == event
    # Hands saved before the director existed still load.
    assert event_from_dict({"kind": "table_talk", "seat": 0, "text": "hi"}) == TableTalk(0, "hi")


def test_live_match_banter_is_in_character_and_well_formed() -> None:
    kinds = ["vince", "margaret", "kai", "random"]
    names = ["Bull-0", "Owl-1", "Cat-2", "Raccoon-3"]
    bots = [create_bot(k, n, seed=i) for i, (k, n) in enumerate(zip(kinds, names, strict=True))]
    events: list[object] = []
    match = Match(bots, MatchConfig(seed=11, chatter=1.0), listeners=[events.append])
    match.run(25)
    talk = [e for e in events if isinstance(e, TableTalk)]
    assert len(talk) > 25, "movie chatter should fill a 25-hand session"
    speakers = {e.seat for e in talk}
    assert len(speakers) >= 3, "more than one character should get lines"
    for line in talk:
        assert line.to != line.seat
        assert line.mood in MOODS | {""}
        if line.mood:  # director lines carry a mood; bots' own lines don't
            voice = voice_for(names[line.seat])
            assert any(t.replace("{to}", "X").split("X")[0] in line.text for t in _all_lines(voice))

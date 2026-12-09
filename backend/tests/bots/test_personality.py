"""Tests for personality bots: traits, tilt, grudges, and table talk."""

from __future__ import annotations

from dataclasses import replace

from backend.arena.match import Match, MatchConfig
from backend.bots.base import Bot
from backend.bots.cast import make_kai, make_margaret, make_vince
from backend.bots.personality import PersonalityBot, PersonalityParams
from backend.bots.random_bot import RandomBot
from backend.bots.registry import create_bot
from backend.bots.talk import RAISE, VINCE_TALK, Talker
from backend.engine.actions import ActionType
from backend.engine.events import HandEnded, HandStarted, PotAwarded, TableTalk
from backend.tests.bots.test_bots import observe_first_decision, play_random_hands


def _params(**overrides: float | int) -> PersonalityParams:
    base = PersonalityParams(
        looseness=0.3,
        aggression=0.4,
        bluff_frequency=0.0,
        tilt_threshold_bb=10.0,
        tilt_hands=3,
        grudge_threshold_bb=5.0,
        grudge_hands=4,
        talk_chance=1.0,
        iterations=800,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def test_talker_respects_cooldown() -> None:
    talker = Talker(VINCE_TALK, cooldown_hands=2, seed=1)
    first = talker.maybe_say(RAISE, chance=1.0)
    assert first is not None
    assert talker.maybe_say(RAISE, chance=1.0) is None
    talker.tick_hand()
    assert talker.maybe_say(RAISE, chance=1.0) is None
    talker.tick_hand()
    assert talker.maybe_say(RAISE, chance=1.0) is not None


def test_loose_bot_calls_wider_than_tight_bot() -> None:
    # T9o faces a large raise: equity sits between the tight and loose call bars.
    obs = observe_first_decision(["As Kd", "Tc 9d", "7h 2s"], "", "0: raise 600")
    assert obs.seat == 1
    assert 0.4 < obs.pot_odds < 0.55
    loose = PersonalityBot("Loose", _params(looseness=0.9, aggression=0.0), VINCE_TALK, seed=1)
    tight = PersonalityBot("Tight", _params(looseness=0.0, aggression=0.0), VINCE_TALK, seed=1)
    loose.bind_seat(1)
    tight.bind_seat(1)
    assert loose.decide(obs).action is ActionType.CALL
    assert tight.decide(obs).action is ActionType.FOLD


def test_bluff_fires_with_high_frequency() -> None:
    obs = observe_first_decision(["7c 2d", "As Kd", "8h 3s"])
    bluffer = PersonalityBot(
        "Bluff",
        _params(looseness=0.0, aggression=0.0, bluff_frequency=1.0),
        VINCE_TALK,
        seed=2,
    )
    bluffer.bind_seat(0)
    decision = bluffer.decide(obs)
    assert decision.action is ActionType.RAISE
    assert "bluffing" in decision.reasoning


def test_tilt_after_big_loss() -> None:
    bot = PersonalityBot("Kai", _params(tilt_threshold_bb=10.0, tilt_hands=3), VINCE_TALK, seed=3)
    bot.bind_seat(0)
    started = HandStarted(
        hand_number=1,
        seed=0,
        button=0,
        small_blind_seat=0,
        big_blind_seat=1,
        small_blind=50,
        big_blind=100,
        names=("Kai", "X"),
        stacks=(10_000, 10_000),
        dealt_in=(0, 1),
    )
    bot.observe(started)
    bot.observe(HandEnded(hand_number=1, stacks=(8_000, 12_000), net=(-2_000, 2_000)))
    assert bot._tilt_remaining == 3
    bot.observe(
        HandStarted(
            hand_number=2,
            seed=0,
            button=1,
            small_blind_seat=1,
            big_blind_seat=0,
            small_blind=50,
            big_blind=100,
            names=("Kai", "X"),
            stacks=(8_000, 12_000),
            dealt_in=(0, 1),
        )
    )
    assert bot._tilt_remaining == 2


def test_grudge_against_pot_winner() -> None:
    bot = PersonalityBot(
        "Vince", _params(grudge_threshold_bb=5.0, grudge_hands=4), VINCE_TALK, seed=4
    )
    bot.bind_seat(0)
    bot.observe(
        HandStarted(
            hand_number=1,
            seed=0,
            button=0,
            small_blind_seat=0,
            big_blind_seat=1,
            small_blind=50,
            big_blind=100,
            names=("Vince", "Rival"),
            stacks=(10_000, 10_000),
            dealt_in=(0, 1),
        )
    )
    bot.observe(
        PotAwarded(
            pot_index=0,
            amount=2_000,
            winners=(1,),
            shares=(2_000,),
            description="Pair of Aces",
        )
    )
    assert bot._grudge_seat == 1
    assert bot._grudge_remaining == 4


def test_cast_presets_differ() -> None:
    assert make_vince().params.aggression > make_margaret().params.aggression
    assert make_vince().params.bluff_frequency > make_margaret().params.bluff_frequency
    assert make_kai().params.tilt_threshold_bb < make_margaret().params.tilt_threshold_bb
    assert make_kai().params.tilt_hands > make_vince().params.tilt_hands


def test_registry_names() -> None:
    assert isinstance(create_bot("vince", "V", seed=1), PersonalityBot)
    assert isinstance(create_bot("margaret", "M", seed=2), PersonalityBot)
    assert isinstance(create_bot("kai", "K", seed=3), PersonalityBot)


def test_personalities_only_choose_legal_actions() -> None:
    bots: list[Bot] = [
        make_vince("Vince", seed=1),
        make_margaret("Margaret", seed=2),
        make_kai("Kai", seed=3),
        RandomBot("R", seed=4),
    ]
    for bot in bots:
        if isinstance(bot, PersonalityBot):
            bot.params = replace(bot.params, iterations=300, bluff_frequency=0.2)
    play_random_hands(bots, hands=25, seed=9)


def test_match_emits_table_talk() -> None:
    events: list[object] = []
    bots: list[Bot] = [make_vince("Vince", seed=1), make_kai("Kai", seed=2)]
    for bot in bots:
        assert isinstance(bot, PersonalityBot)
        bot.params = replace(bot.params, bluff_frequency=0.5, talk_chance=1.0, iterations=400)
    Match(bots, MatchConfig(seed=5), listeners=[events.append]).run(30)
    assert any(isinstance(e, TableTalk) for e in events)

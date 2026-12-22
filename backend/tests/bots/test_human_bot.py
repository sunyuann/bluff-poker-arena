"""HumanBot + sit-and-play integration."""

from __future__ import annotations

import threading

from backend.arena.match import Match, MatchConfig
from backend.bots.human_bot import HumanBot
from backend.bots.rule_bot import RuleBot
from backend.engine.actions import ActionType
from backend.engine.events import AwaitingAction


def test_human_bot_plays_with_submit() -> None:
    human = HumanBot("Hero", timeout_s=5.0)
    match = Match(
        [human, RuleBot("Villain")],
        MatchConfig(starting_stack=500, small_blind=5, big_blind=10, seed=11),
    )

    awaiting: list[AwaitingAction] = []

    def capture(event: object) -> None:
        if isinstance(event, AwaitingAction):
            awaiting.append(event)

    match.listeners.append(capture)

    def auto_act() -> None:
        while match.result.hands_played < 1:
            if human.pending is not None:
                obs = human.pending
                try:
                    if obs.legal.can_check:
                        human.submit(ActionType.CHECK)
                    elif obs.legal.can_call:
                        human.submit(ActionType.CALL)
                    else:
                        human.submit(ActionType.FOLD)
                except RuntimeError:
                    pass  # raced past the decision point

    helper = threading.Thread(target=auto_act, daemon=True)
    helper.start()
    result = match.run(1)
    helper.join(timeout=2)
    assert result.hands_played == 1
    assert len(awaiting) >= 1
    assert awaiting[0].seat == 0

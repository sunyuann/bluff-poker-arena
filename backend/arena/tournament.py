"""Simple freezeout tournament: stacks carry over until one bot remains."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from backend.arena.event_bus import EventBus
from backend.arena.match import Match, MatchConfig, PlayerResult
from backend.bots.base import Bot
from backend.engine.events import Event


@dataclass
class TournamentResult:
    config: MatchConfig
    hands_played: int
    standings: list[PlayerResult]
    final_stacks: list[int]
    eliminated: list[str] = field(default_factory=list)


class Tournament:
    """Run a freezeout until one player has all the chips (or a hand cap)."""

    def __init__(
        self,
        bots: Sequence[Bot],
        config: MatchConfig | None = None,
        bus: EventBus | None = None,
        *,
        tournament_id: str = "tournament",
    ) -> None:
        cfg = config or MatchConfig(reset_stacks=False)
        if cfg.reset_stacks:
            cfg = MatchConfig(
                starting_stack=cfg.starting_stack,
                small_blind=cfg.small_blind,
                big_blind=cfg.big_blind,
                seed=cfg.seed,
                reset_stacks=False,
            )
        self.tournament_id = tournament_id
        self.bus = bus
        listeners = []
        if bus is not None:
            listeners.append(self._bus_listener)
        self.match = Match(bots, cfg, listeners=listeners)
        self.eliminated: list[str] = []

    def _bus_listener(self, event: Event) -> None:
        assert self.bus is not None
        self.bus.publish(event, table_id=self.tournament_id, mode="tournament")

    def run(self, max_hands: int = 10_000) -> TournamentResult:
        result = self.match.run(max_hands)
        # Record bust-outs by final stack order (0 chips = eliminated earlier in spirit).
        named = list(zip((b.name for b in self.match.bots), result.final_stacks, strict=True))
        busted = [name for name, stack in named if stack == 0]
        self.eliminated = busted
        return TournamentResult(
            config=result.config,
            hands_played=result.hands_played,
            standings=sorted(result.players, key=lambda p: p.net_chips, reverse=True),
            final_stacks=result.final_stacks,
            eliminated=busted,
        )

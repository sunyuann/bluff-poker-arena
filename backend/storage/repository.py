"""Persist completed hands and update leaderboard stats."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlmodel import Session, col, select

from backend.arena.serialize import event_to_dict
from backend.engine.events import Event, HandEnded, HandStarted, PotAwarded
from backend.stats.replay import HandSeatStats, analyze_hand_events
from backend.storage.models import BotStat, HandRecord


def _pct(numer: int, denom: int) -> float:
    return 0.0 if denom == 0 else round(100.0 * numer / denom, 1)


class HandRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save_hand(
        self,
        *,
        table_id: str,
        events: Sequence[Event],
        corrections: Sequence[int] | None = None,
        errors: Sequence[int] | None = None,
    ) -> HandRecord:
        started = next(e for e in events if isinstance(e, HandStarted))
        ended = next(e for e in events if isinstance(e, HandEnded))
        winners = {
            seat
            for e in events
            if isinstance(e, PotAwarded) and e.pot_index == 0
            for seat in e.winners
        }
        event_dicts = [event_to_dict(e) for e in events]
        seat_stats = analyze_hand_events(event_dicts)
        record = HandRecord(
            table_id=table_id,
            hand_number=started.hand_number,
            seed=None if started.seed is None else str(started.seed),
            button=started.button,
            small_blind=started.small_blind,
            big_blind=started.big_blind,
            players_json=json.dumps(list(started.names)),
            stacks_start_json=json.dumps(list(started.stacks)),
            stacks_end_json=json.dumps(list(ended.stacks)),
            net_json=json.dumps(list(ended.net)),
            events_json=json.dumps(event_dicts),
        )
        self.session.add(record)

        corr = list(corrections) if corrections is not None else [0] * len(started.names)
        err = list(errors) if errors is not None else [0] * len(started.names)
        for seat, name in enumerate(started.names):
            hs = seat_stats.get(seat, HandSeatStats())
            self._touch_stat(
                name,
                hands=1,
                won=1 if seat in winners else 0,
                net=ended.net[seat],
                corrections=corr[seat] if seat < len(corr) else 0,
                errors=err[seat] if seat < len(err) else 0,
                big_blind=started.big_blind,
                hand_stats=hs,
            )
        self.session.commit()
        self.session.refresh(record)
        return record

    def _touch_stat(
        self,
        name: str,
        *,
        hands: int,
        won: int,
        net: int,
        corrections: int,
        errors: int,
        big_blind: int,
        hand_stats: HandSeatStats,
    ) -> None:
        stat = self.session.get(BotStat, name)
        if stat is None:
            stat = BotStat(name=name)
            self.session.add(stat)
        stat.hands_played += hands
        stat.hands_won += won
        stat.net_chips += net
        stat.corrections += corrections
        stat.errors += errors
        stat.big_blind_sum += big_blind
        stat.vpip_opportunities += hand_stats.vpip_opportunity
        stat.vpip_hands += hand_stats.vpip
        stat.pfr_opportunities += hand_stats.pfr_opportunity
        stat.pfr_hands += hand_stats.pfr
        stat.aggressive_actions += hand_stats.aggressive_actions
        stat.bluff_actions += hand_stats.bluff_actions
        stat.tilt_events += hand_stats.tilt_events

    def get_hand(self, hand_id: int) -> HandRecord | None:
        return self.session.get(HandRecord, hand_id)

    def list_hands(
        self, *, table_id: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[HandRecord]:
        stmt = select(HandRecord).order_by(col(HandRecord.id).desc()).offset(offset).limit(limit)
        if table_id is not None:
            stmt = stmt.where(HandRecord.table_id == table_id)
        return list(self.session.exec(stmt).all())

    def leaderboard(self) -> list[dict[str, Any]]:
        stats = list(self.session.exec(select(BotStat)).all())
        rows: list[dict[str, Any]] = []
        for s in stats:
            bb100 = (
                0.0
                if s.hands_played == 0 or s.big_blind_sum == 0
                else s.net_chips / (s.big_blind_sum / s.hands_played) / s.hands_played * 100
            )
            rows.append(
                {
                    "name": s.name,
                    "hands_played": s.hands_played,
                    "hands_won": s.hands_won,
                    "net_chips": s.net_chips,
                    "bb_per_100": round(bb100, 2),
                    "corrections": s.corrections,
                    "errors": s.errors,
                    "vpip": _pct(s.vpip_hands, s.vpip_opportunities),
                    "pfr": _pct(s.pfr_hands, s.pfr_opportunities),
                    "bluff_frequency": _pct(s.bluff_actions, max(s.aggressive_actions, 1))
                    if s.aggressive_actions
                    else 0.0,
                    "tilt_events": s.tilt_events,
                }
            )
        rows.sort(key=lambda r: r["bb_per_100"], reverse=True)
        return rows

    def replay_events(self, hand_id: int) -> list[dict[str, Any]] | None:
        record = self.get_hand(hand_id)
        if record is None:
            return None
        return json.loads(record.events_json)  # type: ignore[no-any-return]

    def recompute_poker_stats(self) -> int:
        """Rebuild VPIP/PFR/bluff/tilt counters from stored hand histories.

        Leaves chip / win totals untouched. Returns the number of hands scanned.
        """
        hands = list(self.session.exec(select(HandRecord)).all())
        totals: dict[str, HandSeatStats] = {}
        for record in hands:
            names = json.loads(record.players_json)
            events = json.loads(record.events_json)
            for seat, hs in analyze_hand_events(events).items():
                if seat >= len(names):
                    continue
                name = names[seat]
                agg = totals.setdefault(name, HandSeatStats())
                agg.vpip_opportunity += hs.vpip_opportunity
                agg.vpip += hs.vpip
                agg.pfr_opportunity += hs.pfr_opportunity
                agg.pfr += hs.pfr
                agg.aggressive_actions += hs.aggressive_actions
                agg.bluff_actions += hs.bluff_actions
                agg.tilt_events += hs.tilt_events

        for name, hs in totals.items():
            stat = self.session.get(BotStat, name)
            if stat is None:
                continue
            stat.vpip_opportunities = hs.vpip_opportunity
            stat.vpip_hands = hs.vpip
            stat.pfr_opportunities = hs.pfr_opportunity
            stat.pfr_hands = hs.pfr
            stat.aggressive_actions = hs.aggressive_actions
            stat.bluff_actions = hs.bluff_actions
            stat.tilt_events = hs.tilt_events
        self.session.commit()
        return len(hands)

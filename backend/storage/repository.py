"""Persist completed hands and update leaderboard stats."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlmodel import Session, col, select

from backend.arena.serialize import event_to_dict
from backend.engine.events import Event, HandEnded, HandStarted, PotAwarded
from backend.storage.models import BotStat, HandRecord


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
            events_json=json.dumps([event_to_dict(e) for e in events]),
        )
        self.session.add(record)

        corr = list(corrections) if corrections is not None else [0] * len(started.names)
        err = list(errors) if errors is not None else [0] * len(started.names)
        for seat, name in enumerate(started.names):
            self._touch_stat(
                name,
                hands=1,
                won=1 if seat in winners else 0,
                net=ended.net[seat],
                corrections=corr[seat] if seat < len(corr) else 0,
                errors=err[seat] if seat < len(err) else 0,
                big_blind=started.big_blind,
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
                }
            )
        rows.sort(key=lambda r: r["bb_per_100"], reverse=True)
        return rows

    def replay_events(self, hand_id: int) -> list[dict[str, Any]] | None:
        record = self.get_hand(hand_id)
        if record is None:
            return None
        return json.loads(record.events_json)  # type: ignore[no-any-return]

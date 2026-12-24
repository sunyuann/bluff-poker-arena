"""Convert engine events to JSON-friendly dicts (and back for replays)."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from backend.engine.cards import Card
from backend.engine.events import (
    ActionCorrected,
    AwaitingAction,
    BlindPosted,
    BotReasoning,
    DecisionInsight,
    Event,
    HandEnded,
    HandStarted,
    HoleCardsDealt,
    Narration,
    PlayerActed,
    PlayerToAct,
    PotAwarded,
    RangeUpdate,
    ShowdownRevealed,
    StreetDealt,
    StreetEquities,
    TableTalk,
    TiltStarted,
    UncalledBetReturned,
)
from backend.engine.observation import Street

_EVENT_TYPES: dict[str, type[Event]] = {
    cls.kind: cls
    for cls in (
        HandStarted,
        BlindPosted,
        HoleCardsDealt,
        StreetDealt,
        PlayerActed,
        PlayerToAct,
        UncalledBetReturned,
        ShowdownRevealed,
        PotAwarded,
        HandEnded,
        ActionCorrected,
        BotReasoning,
        DecisionInsight,
        TableTalk,
        Narration,
        AwaitingAction,
        TiltStarted,
        StreetEquities,
        RangeUpdate,
    )
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, Card):
        return str(value)
    if isinstance(value, Street):
        return value.label
    if isinstance(value, Enum):
        return value.value if isinstance(value.value, (str, int)) else value.name.lower()
    if isinstance(value, tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _jsonable(getattr(value, f.name)) for f in fields(value)}
    return value


def event_to_dict(event: Event) -> dict[str, Any]:
    """Spectator-oriented dict with a ``kind`` discriminator."""
    payload = {f.name: _jsonable(getattr(event, f.name)) for f in fields(event)}
    return {"kind": event.kind, **payload}


def event_from_dict(data: dict[str, Any]) -> Event:
    """Rebuild an event from :func:`event_to_dict` output (best-effort for replays)."""
    kind = data["kind"]
    cls = _EVENT_TYPES[kind]
    kwargs = {k: v for k, v in data.items() if k != "kind"}
    # Rehydrate cards and enums where needed.
    if "cards" in kwargs and kwargs["cards"] is not None:
        kwargs["cards"] = tuple(
            Card.from_str(c) if isinstance(c, str) else c for c in kwargs["cards"]
        )
    for key in ("board", "best"):
        if key in kwargs and kwargs[key] is not None:
            kwargs[key] = tuple(Card.from_str(c) if isinstance(c, str) else c for c in kwargs[key])
    if "street" in kwargs and isinstance(kwargs["street"], str):
        kwargs["street"] = Street[kwargs["street"].upper()]
    # PlayerActed uses ActionType; DecisionInsight keeps a plain string label.
    if kind != DecisionInsight.kind and "action" in kwargs and isinstance(kwargs["action"], str):
        from backend.engine.actions import ActionType

        kwargs["action"] = ActionType(kwargs["action"])
    if "stacks" in kwargs:
        kwargs["stacks"] = tuple(kwargs["stacks"])
    if "net" in kwargs:
        kwargs["net"] = tuple(kwargs["net"])
    if "names" in kwargs:
        kwargs["names"] = tuple(kwargs["names"])
    if "dealt_in" in kwargs:
        kwargs["dealt_in"] = tuple(kwargs["dealt_in"])
    if "winners" in kwargs:
        kwargs["winners"] = tuple(kwargs["winners"])
    if "shares" in kwargs:
        kwargs["shares"] = tuple(kwargs["shares"])
    if "seats" in kwargs:
        kwargs["seats"] = tuple(kwargs["seats"])
    if "equities" in kwargs:
        kwargs["equities"] = tuple(float(x) for x in kwargs["equities"])
    if "mix" in kwargs and kwargs["mix"] is not None:
        kwargs["mix"] = tuple(tuple(pair) for pair in kwargs["mix"])
    if "heat" in kwargs and kwargs["heat"] is not None:
        kwargs["heat"] = tuple(tuple(float(x) for x in row) for row in kwargs["heat"])
    if "mass" in kwargs and kwargs["mass"] is not None:
        kwargs["mass"] = tuple(float(x) for x in kwargs["mass"])
    # DecisionInsight.action is a plain string label, not ActionType.
    if cls is DecisionInsight and "action" in kwargs and not isinstance(kwargs["action"], str):
        raw = kwargs["action"]
        kwargs["action"] = str(raw.value if hasattr(raw, "value") else raw)
    # Ignore unknown keys so older/newer event payloads still load.
    allowed = {f.name for f in fields(cls)}
    kwargs = {k: v for k, v in kwargs.items() if k in allowed}
    return cls(**kwargs)


def events_to_jsonable(events: list[Event]) -> list[dict[str, Any]]:
    return [event_to_dict(e) for e in events]

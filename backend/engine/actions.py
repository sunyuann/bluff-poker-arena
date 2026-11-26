"""Betting actions and the set of legal actions at a decision point."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ActionType(StrEnum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"  # first wager on a street
    RAISE = "raise"  # increase an existing wager (the preflop big blind counts as a bet)


AGGRESSIVE = frozenset({ActionType.BET, ActionType.RAISE})


class IllegalActionError(ValueError):
    """Raised by the engine when an action is not legal. Bots never see this:
    their decisions are corrected with :meth:`LegalActions.correct` first."""


@dataclass(frozen=True, slots=True)
class Action:
    """A betting action.

    For BET and RAISE, ``amount`` is the player's *total* wager on this street
    after the action ("raise to"), not the increment. Other actions ignore it
    and it is normalised to 0.
    """

    type: ActionType
    amount: int = 0

    def __post_init__(self) -> None:
        if self.type not in AGGRESSIVE and self.amount != 0:
            object.__setattr__(self, "amount", 0)

    @classmethod
    def fold(cls) -> Action:
        return cls(ActionType.FOLD)

    @classmethod
    def check(cls) -> Action:
        return cls(ActionType.CHECK)

    @classmethod
    def call(cls) -> Action:
        return cls(ActionType.CALL)

    @classmethod
    def bet(cls, amount: int) -> Action:
        return cls(ActionType.BET, amount)

    @classmethod
    def raise_to(cls, amount: int) -> Action:
        return cls(ActionType.RAISE, amount)

    def __str__(self) -> str:
        return f"{self.type} {self.amount}" if self.type in AGGRESSIVE else str(self.type)


@dataclass(frozen=True, slots=True)
class LegalActions:
    """What the player to act may do.

    ``raise_type`` is BET when nobody has wagered on this street, RAISE when
    someone has, and ``None`` when raising is not allowed. Raising is not
    allowed when the player cannot cover more than a call, when nobody is left
    who could respond, or when an incomplete all-in raise did not re-open the
    betting to this player.
    """

    can_check: bool
    call_amount: int
    raise_type: ActionType | None
    min_raise_to: int
    max_raise_to: int

    @property
    def can_fold(self) -> bool:
        # Folding when you could check for free is pointless. This engine treats
        # it as illegal, and correct() turns it into a check.
        return not self.can_check

    @property
    def can_call(self) -> bool:
        return self.call_amount > 0

    @property
    def can_raise(self) -> bool:
        return self.raise_type is not None

    def is_legal(self, action: Action) -> bool:
        match action.type:
            case ActionType.FOLD:
                return self.can_fold
            case ActionType.CHECK:
                return self.can_check
            case ActionType.CALL:
                return self.can_call
            case ActionType.BET | ActionType.RAISE:
                return (
                    action.type == self.raise_type
                    and self.min_raise_to <= action.amount <= self.max_raise_to
                )

    def clamp_raise_to(self, amount: int) -> int:
        """Clamp a raise-to amount into ``[min_raise_to, max_raise_to]``."""
        return max(self.min_raise_to, min(amount, self.max_raise_to))

    def passive_action(self) -> Action:
        """Check if free, otherwise call. Never folds."""
        return Action.check() if self.can_check else Action.call()

    def safe_default(self) -> Action:
        """Check if free, otherwise fold. Used when a bot fails to decide."""
        return Action.check() if self.can_check else Action.fold()

    def correct(self, action_type: ActionType, amount: int = 0) -> tuple[Action, str | None]:
        """Map any requested action to the nearest legal one.

        "Nearest" means the legal action closest in chips committed and intent:

        * fold when checking is free becomes a check;
        * check when facing a bet becomes a fold, because the player wanted to
          put in no chips;
        * call with nothing to call becomes a check;
        * BET and RAISE are interchangeable, and the amount is clamped to the
          legal range. If raising is not allowed, the action becomes a call or a
          check.

        Returns the legal action and a note explaining the correction, or
        ``None`` if the request was already legal.
        """
        requested = Action(action_type, amount)
        if self.is_legal(requested):
            return requested, None

        corrected: Action
        if action_type in AGGRESSIVE:
            if self.raise_type is None:
                corrected = self.passive_action()
            else:
                corrected = Action(self.raise_type, self.clamp_raise_to(amount))
        elif action_type == ActionType.FOLD:
            corrected = Action.check()
        elif action_type == ActionType.CHECK:
            corrected = Action.fold()
        else:  # CALL with nothing to call
            corrected = Action.check()
        return corrected, f"illegal action '{requested}' corrected to '{corrected}'"

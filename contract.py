"""Only value types and errors are shared between the two algorithms."""

from typing import Literal, NamedTuple


class Balance(NamedTuple):
    available: int = 0
    reserved: int = 0
    captured: int = 0


class Hold(NamedTuple):
    owner: str
    amount: int
    status: Literal["open", "captured", "released"] = "open"


class Snapshot(NamedTuple):
    accounts: dict[str, Balance]
    holds: dict[str, Hold]


class LedgerError(ValueError):
    """Rejections leave all state, including the key registry, unchanged."""


class InvalidInput(LedgerError):
    pass


class IdempotencyConflict(LedgerError):
    pass


class ReservationExists(LedgerError):
    pass


class InsufficientFunds(LedgerError):
    pass


class UnknownReservation(LedgerError):
    pass


class ReservationClosed(LedgerError):
    pass


class ExcessCapture(LedgerError):
    pass

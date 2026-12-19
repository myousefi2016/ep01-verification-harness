"""An in-memory credit ledger for sequential commands."""

from contract import (
    Balance,
    ExcessCapture,
    Hold,
    IdempotencyConflict,
    InsufficientFunds,
    InvalidInput,
    ReservationClosed,
    ReservationExists,
    Snapshot,
    UnknownReservation,
)

type Payload = tuple[str | int, ...]


def _validate(*ids: str, amount: int = 1) -> None:
    if not all(type(value) is str and value for value in ids):
        raise InvalidInput
    if type(amount) is not int or amount <= 0:
        raise InvalidInput


class Ledger:
    def __init__(self) -> None:
        self._accounts: dict[str, Balance] = {}
        self._holds: dict[str, Hold] = {}
        self._receipts: dict[str, tuple[Payload, Balance]] = {}

    def balance(self, account_id: str) -> Balance:
        _validate(account_id)
        return self._accounts.get(account_id, Balance())

    def snapshot(self) -> Snapshot:
        return Snapshot(self._accounts.copy(), self._holds.copy())

    def _lookup(self, key: str, request: Payload) -> Balance | None:
        saved = self._receipts.get(key)
        if saved is None:
            return None
        payload, result = saved
        if payload != request:
            raise IdempotencyConflict
        return result

    def _commit(self, owner: str, key: str, request: Payload) -> Balance:
        result = self._accounts[owner]
        self._receipts[key] = (request, result)
        return result

    def deposit(
        self, account_id: str, amount_cents: int, idempotency_key: str
    ) -> Balance:
        key = idempotency_key
        _validate(account_id, key, amount=amount_cents)
        request = ("deposit", account_id, amount_cents)
        prior = self._lookup(key, request)
        if prior is not None:
            return prior
        b = self.balance(account_id)
        self._accounts[account_id] = b._replace(available=b.available + amount_cents)
        return self._commit(account_id, key, request)

    def reserve(
        self,
        account_id: str,
        amount_cents: int,
        reservation_id: str,
        idempotency_key: str,
    ) -> Balance:
        key = idempotency_key
        _validate(account_id, reservation_id, key, amount=amount_cents)
        request = ("reserve", account_id, amount_cents, reservation_id)
        prior = self._lookup(key, request)
        if prior is not None:
            return prior
        if reservation_id in self._holds:
            raise ReservationExists
        b = self.balance(account_id)
        if amount_cents > b.available:
            raise InsufficientFunds
        self._holds[reservation_id] = Hold(account_id, amount_cents)
        self._accounts[account_id] = Balance(
            b.available - amount_cents, b.reserved + amount_cents, b.captured
        )
        return self._commit(account_id, key, request)

    def _get(self, reservation_id: str) -> Hold:
        if reservation_id not in self._holds:
            raise UnknownReservation
        return self._holds[reservation_id]

    def _unhold(self, hold: Hold, amount: int) -> None:
        b = self.balance(hold.owner)
        self._accounts[hold.owner] = Balance(
            b.available + amount, b.reserved - amount, b.captured
        )

    def _charge(self, hold: Hold, amount: int) -> None:
        b = self.balance(hold.owner)
        self._accounts[hold.owner] = Balance(
            b.available - amount, b.reserved, b.captured + amount
        )

    def capture(
        self, reservation_id: str, amount_cents: int, idempotency_key: str
    ) -> Balance:
        key = idempotency_key
        _validate(reservation_id, key, amount=amount_cents)
        request = ("capture", reservation_id, amount_cents)
        prior = self._lookup(key, request)
        if prior is not None:
            return prior
        hold = self._get(reservation_id)
        if hold.status != "open":
            raise ReservationClosed
        if amount_cents > hold.amount:
            raise ExcessCapture
        self._unhold(hold, hold.amount)
        self._holds[reservation_id] = hold._replace(status="captured")
        self._charge(hold, amount_cents)
        return self._commit(hold.owner, key, request)

    def release(self, reservation_id: str, idempotency_key: str) -> Balance:
        key = idempotency_key
        _validate(reservation_id, key)
        request = ("release", reservation_id)
        prior = self._lookup(key, request)
        if prior is not None:
            return prior
        hold = self._get(reservation_id)
        if hold.status != "open":
            raise ReservationClosed
        self._unhold(hold, hold.amount)
        self._holds[reservation_id] = hold._replace(status="released")
        return self._commit(hold.owner, key, request)

"""A slow reference book. Balances are queries, never mutable counters."""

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


def check(*names: str, cents: int = 1) -> None:
    if any(type(x) is not str or not x for x in names):
        raise InvalidInput
    if type(cents) is not int or cents < 1:
        raise InvalidInput


class Oracle:
    def __init__(self) -> None:
        self.deposits: list[tuple[str, int]] = []
        self.charges: list[tuple[str, int]] = []
        self.holds: dict[str, Hold] = {}
        self.receipts: dict[str, tuple[tuple[object, ...], Balance]] = {}

    def balance(self, account_id: str) -> Balance:
        check(account_id)
        paid = sum(n for a, n in self.charges if a == account_id)
        funds = sum(n for a, n in self.deposits if a == account_id)
        live = sum(
            h.amount
            for h in self.holds.values()
            if h.owner == account_id and h.status == "open"
        )
        return Balance(funds - paid - live, live, paid)

    def snapshot(self) -> Snapshot:
        owners = {a for a, _ in self.deposits}
        return Snapshot({a: self.balance(a) for a in owners}, self.holds.copy())

    def _apply(self, key: str, op: str, account: str, n: int, rid: str) -> Balance:
        request = (op, account, n, rid)
        if key in self.receipts:
            original, answer = self.receipts[key]
            if original != request:
                raise IdempotencyConflict
            return answer

        if op == "deposit":
            self.deposits.append((account, n))
        elif op == "reserve":
            if rid in self.holds:
                raise ReservationExists
            if self.balance(account).available < n:
                raise InsufficientFunds
            self.holds[rid] = Hold(account, n)
        else:
            if rid not in self.holds:
                raise UnknownReservation
            account, limit, state = self.holds[rid]
            if state != "open":
                raise ReservationClosed
            if op == "capture":
                if n > limit:
                    raise ExcessCapture
                self.charges.append((account, n))
                self.holds[rid] = Hold(account, limit, "captured")
            else:
                self.holds[rid] = Hold(account, limit, "released")
        result = self.balance(account)
        self.receipts[key] = (request, result)
        return result

    def deposit(
        self, account_id: str, amount_cents: int, idempotency_key: str
    ) -> Balance:
        check(account_id, idempotency_key, cents=amount_cents)
        return self._apply(idempotency_key, "deposit", account_id, amount_cents, "")

    def reserve(
        self,
        account_id: str,
        amount_cents: int,
        reservation_id: str,
        idempotency_key: str,
    ) -> Balance:
        check(account_id, idempotency_key, reservation_id, cents=amount_cents)
        return self._apply(
            idempotency_key, "reserve", account_id, amount_cents, reservation_id
        )

    def capture(
        self, reservation_id: str, amount_cents: int, idempotency_key: str
    ) -> Balance:
        check(reservation_id, idempotency_key, cents=amount_cents)
        return self._apply(idempotency_key, "capture", "", amount_cents, reservation_id)

    def release(self, reservation_id: str, idempotency_key: str) -> Balance:
        check(reservation_id, idempotency_key)
        return self._apply(idempotency_key, "release", "", 0, reservation_id)

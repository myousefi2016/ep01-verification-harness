# Credit reservation ledger

One in-memory ledger, sequential requests, one currency. Each command returns an immutable receipt for the affected account in **integer cents**, ordered as `Balance(available, reserved, captured)`. Captured means cumulative settled spending. Every new account starts at zero.

## State invariants

For every account, after every call including rejection and replay, let `deposited` count its successfully applied deposits exactly once. Let `open_holds` contain its active reservations.

```python
assert available >= 0
assert reserved >= 0
assert captured >= 0
assert available + reserved + captured == deposited
assert reserved == sum(h.amount for h in open_holds)
```

A command affects only the named account or the reservation's owner. A reservation may leave the open state exactly once. Closed IDs stay in the ledger.

## Request order

1. Validate shape. Account IDs, reservation IDs and keys are nonempty, case-sensitive Python strings. Amounts are positive Python integers. Reject booleans, floats, subclasses and invalid arguments with `InvalidInput`.
2. Check the key globally across all accounts and operations in this ledger. The payload includes the operation and all arguments except its key. Same key and same payload return the original receipt without mutation, even after later state changes. Same key and different valid payload raise `IdempotencyConflict`.
3. Check operation preconditions in the order below. A rejection changes nothing and never consumes a key. On success apply the transition and remember the receipt together.

## Transitions

| Method | Preconditions and effects |
| --- | --- |
| `deposit(account_id, amount_cents, idempotency_key)` | Add the amount to available. |
| `reserve(account_id, amount_cents, reservation_id, idempotency_key)` | Reject a reused ID with `ReservationExists`, then insufficient available credit with `InsufficientFunds`. Move the amount from available to reserved and open the hold. |
| `capture(reservation_id, amount_cents, idempotency_key)` | Require an open hold. Reject an amount above its value with `ExcessCapture`. Remove the whole hold from reserved, add the charge to captured, return the difference to available and mark the hold captured. |
| `release(reservation_id, idempotency_key)` | Require an open hold. Move its full value from reserved to available and mark it released. |

Requiring an open hold first rejects an unknown ID with `UnknownReservation`, then a closed hold with `ReservationClosed`. All errors derive from `LedgerError`. Exception type identifies the rejection. Use `balance(account_id)` for the current balance or `snapshot()` for copies of balances and holds. Neither read changes the ledger.

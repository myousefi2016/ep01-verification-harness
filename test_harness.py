"""Test the observable state, the returned receipt and independent invariants."""

from collections import Counter
from itertools import combinations
from random import Random
from typing import NamedTuple, cast

import pytest

from contract import Balance, IdempotencyConflict, InvalidInput, LedgerError, Snapshot
from ledger import Ledger as Fixed
from ledger_naive_ai import Ledger as Naive
from oracle_model import Oracle
from subject import subject

SEED = 2026
EPISODES = 200
STEPS = 50


class Op(NamedTuple):
    method: str
    key: str
    account: str = "a"
    cents: int = 0
    rid: str = "r"

    def __str__(self) -> str:
        match self.method:
            case "deposit":
                args = self.account, self.cents, self.key
                return f"deposit{args!r}"
            case "reserve":
                return f"reserve{(self.account, self.cents, self.rid, self.key)!r}"
            case "capture":
                return f"capture{(self.rid, self.cents, self.key)!r}"
            case "release":
                return f"release{(self.rid, self.key)!r}"
            case _:
                raise AssertionError(self.method)


type Book = Fixed | Naive | Oracle
type Answer = Balance | type[LedgerError]


def apply(book: Book, op: Op) -> Answer:
    try:
        match op.method:
            case "deposit":
                return book.deposit(op.account, op.cents, op.key)
            case "reserve":
                return book.reserve(op.account, op.cents, op.rid, op.key)
            case "capture":
                return book.capture(op.rid, op.cents, op.key)
            case "release":
                return book.release(op.rid, op.key)
            case _:
                raise AssertionError(op.method)
    except LedgerError as error:
        return type(error)


def violations(state: Snapshot, deposited: Counter[str]) -> tuple[str, ...]:
    problems: set[str] = set()
    if set(state.accounts) != set(deposited):
        problems.add("missing or extra account")
    live: Counter[str] = Counter()
    for hold in state.holds.values():
        if hold.owner not in state.accounts or hold.amount <= 0:
            problems.add("invalid hold")
        if hold.status == "open":
            live[hold.owner] += hold.amount
    for owner, balance in state.accounts.items():
        available, reserved, captured = balance
        if any(type(part) is not int for part in balance):
            problems.add("non-integer balance")
        if min(balance) < 0:
            problems.add("negative balance")
        if available + reserved + captured != deposited[owner]:
            problems.add("conservation")
        if reserved != live[owner]:
            problems.add("reserved != open holds")
    return tuple(sorted(problems))


class Failure(NamedTuple):
    kind: str
    owner: str
    expected: Answer
    actual: Answer
    want: Balance
    got: Balance
    broken: tuple[str, ...]


def compare(trace: list[Op]) -> tuple[int, Failure] | None:
    candidate = subject()
    oracle = Oracle()
    seen: dict[str, tuple[Op, Balance]] = {}
    deposited: Counter[str] = Counter()
    for step, op in enumerate(trace, start=1):
        before = oracle.snapshot()
        expected = apply(oracle, op)
        actual = apply(candidate, op)
        model = oracle.snapshot()
        state = candidate.snapshot()
        broken: tuple[str, ...] = ()
        if op.key in seen:
            earlier, receipt = seen[op.key]
            if earlier == op:
                assert expected == receipt and model == before
                if actual != receipt or state != before:
                    broken = ("idempotent replay",)
            else:
                assert expected is IdempotencyConflict
                if actual is not IdempotencyConflict or state != before:
                    broken = ("key conflict",)
        if isinstance(expected, Balance):
            if op.key not in seen:
                seen[op.key] = (op, expected)
                if op.method == "deposit":
                    deposited[op.account] += op.cents
        else:
            assert model == before
        assert not violations(model, deposited)
        broken += violations(state, deposited)
        if actual != expected or state != model or broken:
            owner = op.account
            if op.method in ("capture", "release") and op.rid in model.holds:
                owner = model.holds[op.rid].owner
            failure = Failure(
                op.method,
                owner,
                expected,
                actual,
                oracle.balance(owner),
                candidate.balance(owner),
                broken,
            )
            return step, failure
    return None


def shrink(trace: list[Op], target: Failure) -> list[Op]:
    """Delete commands, preserving the exact first mismatch, then prove minimality."""

    def reproduces(seq: list[Op]) -> bool:
        outcome = compare(seq)
        return outcome is not None and outcome[1] == target

    # Start coarse, then retry single deletions until none succeed.
    width = len(trace) // 2
    while width:
        i = 0
        while i + width <= len(trace):
            smaller = trace[:i] + trace[i + width :]
            if reproduces(smaller):
                trace = smaller
                i = 0
            else:
                i += 1
        width //= 2
    # For these small witnesses, rule out every shorter subsequence, even
    # when 2 or more deletions have to be made together.
    if len(trace) <= 10:
        for size in range(1, len(trace)):
            for sub in combinations(trace, size):
                if reproduces(list(sub)):
                    return list(sub)
    return trace


def describe(answer: Answer) -> str:
    return repr(tuple(answer)) if isinstance(answer, Balance) else answer.__name__


def check(trace: list[Op], label: str) -> None:
    finding = compare(trace)
    if finding is None:
        return
    step, failure = finding
    minimal = shrink(trace[:step], failure)
    assert compare(minimal) == (len(minimal), failure)
    lines = [
        f"{label} | {step} -> {len(minimal)} steps",
        *map(str, minimal),
        f"Oracle Model: {tuple(failure.want)}",
        f"AI Implementation: {tuple(failure.got)}",
        f"Expected result: {describe(failure.expected)}",
        f"Actual result: {describe(failure.actual)}",
        f"Broken invariants: {', '.join(failure.broken) or 'none'}",
    ]
    pytest.fail("\n".join(lines), pytrace=False)


def probe(case: str) -> list[Op]:
    # A second tenant provides independent interleavings for the shrinker.
    rng = Random(SEED)
    capture = Op("capture", "c", cents=500)
    focus = [Op("deposit", "d", cents=1000), Op("reserve", "h", cents=500)]
    match case:
        case "retry":
            focus += [capture, capture]
        case "partial":
            focus += [Op("capture", "c", cents=250)]
        case "closed":
            focus += [capture, Op("release", "x")]
        case _:
            raise AssertionError(case)
    trace = [focus.pop(0)]
    while len(trace) + len(focus) < STEPS:
        i = len(trace)
        if i in (17, 31) and len(focus) > 1:
            trace.append(focus.pop(0))
            continue
        key = f"k{i}"
        rid = f"s{rng.randrange(12)}"
        amount = rng.randint(1, 1000)
        trace.append(
            rng.choice(
                [
                    Op("deposit", key, "b", amount),
                    Op("reserve", key, "b", amount, rid),
                    Op("release", key, rid=rid),
                ]
            )
        )
    return trace + focus


@pytest.mark.parametrize("case", ["retry", "partial", "closed"])
def test_adversarial_interleavings(case: str) -> None:
    trace = probe(case)
    assert len(trace) == STEPS
    check(trace, case)


def draw(rng: Random, history: list[Op], model: Oracle) -> Op:
    """Bias towards live holds and previously accepted keys, keeping invalid moves."""
    key = f"k{len(history)}"
    prior = [x for x in history if x.key in model.receipts]
    roll = rng.random()
    if prior and roll < 0.18:
        return rng.choice(prior)
    if prior and roll < 0.28:
        return Op("deposit", rng.choice(prior).key, "other", 1)

    owner = rng.choice(["a", "b", "c"])
    funds = model.balance(owner).available
    if roll < 0.48 or not model.deposits:
        return Op("deposit", key, owner, rng.randint(1, 5000))
    if roll < 0.73:
        rid = f"r{rng.randrange(22)}"
        n = rng.choice([1, funds, funds + 1, rng.randint(1, max(funds, 1))])
        return Op("reserve", key, owner, n, rid)
    open_ids = [r for r, h in model.holds.items() if h.status == "open"]
    other_ids = [*model.holds, "unknown"]
    rid = rng.choice(open_ids if open_ids and rng.random() < 0.75 else other_ids)
    limit = model.holds[rid].amount if rid in model.holds else 100
    if roll < 0.90:
        n = rng.choice([limit, limit + 1, rng.randint(1, limit), 1])
        return Op("capture", key, cents=n, rid=rid)
    return Op("release", key, rid=rid)


def test_randomized(capsys: pytest.CaptureFixture[str]) -> None:
    rng = Random(SEED)
    counts: Counter[str] = Counter()
    for index in range(EPISODES):
        trace: list[Op] = []
        generator = Oracle()
        for _ in range(STEPS):
            op = draw(rng, trace, generator)
            trace.append(op)
            result = apply(generator, op)
            counts[op.method if isinstance(result, Balance) else result.__name__] += 1
        check(trace, f"seed={SEED} episode={index}")
    assert counts.total() == 10_000
    assert all(
        counts[k] > 0
        for k in (
            "deposit",
            "reserve",
            "capture",
            "release",
            "IdempotencyConflict",
            "InvalidInput",
            "ReservationExists",
            "InsufficientFunds",
            "ExcessCapture",
            "UnknownReservation",
            "ReservationClosed",
        )
    )
    with capsys.disabled():
        print(f"\n{counts.total():,} randomized transitions passed")
        print(f"seed={SEED} episodes={EPISODES} steps={STEPS}")
        for name, total in sorted(counts.items()):
            print(f"{name}: {total}")


def test_contract_edges() -> None:
    # The cast injects out-of-contract runtime types without silencing mypy.
    for book in (subject(), Oracle()):
        for bad in (0, -1, True, False, 1.0, "1", None):
            value = cast(int, bad)
            with pytest.raises(InvalidInput):
                book.deposit("a", value, "d")
            with pytest.raises(InvalidInput):
                book.reserve("a", value, "r", "h")
            with pytest.raises(InvalidInput):
                book.capture("r", value, "c")
        with pytest.raises(InvalidInput):
            book.release("", "x")
        assert book.snapshot() == Snapshot({}, {})
    check(
        [
            Op("reserve", "h", cents=500),
            Op("deposit", "d", cents=10**30),
            Op("reserve", "h", cents=500),
            Op("deposit", "d", cents=10**30),
            Op("deposit", "d", cents=999),
            Op("release", "d"),
            Op("capture", "c", cents=501),
            Op("release", "x"),
            Op("release", "x"),
            Op("reserve", "h", cents=500),
            Op("reserve", "y", cents=500),
        ],
        "edge cases",
    )

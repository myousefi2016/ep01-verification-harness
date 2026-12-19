"""Individually reasonable happy paths for the demo. Each starts from empty."""

from contract import Balance
from subject import subject


def test_new_account() -> None:
    assert subject().balance("a") == Balance(0, 0, 0)


def test_deposit() -> None:
    assert subject().deposit("a", 1000, "d") == Balance(1000, 0, 0)


def test_accumulation() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    assert book.deposit("a", 1, "e") == Balance(1001, 0, 0)


def test_account_isolation() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    assert book.balance("b") == Balance()


def test_retry_deposit() -> None:
    book = subject()
    first = book.deposit("a", 1000, "d")
    assert book.deposit("a", 1000, "d") == first
    assert book.balance("a") == first


def test_reserve() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    assert book.reserve("a", 500, "r", "h") == Balance(500, 500, 0)


def test_reserve_every_cent() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    assert book.reserve("a", 1000, "r", "h") == Balance(0, 1000, 0)


def test_multiple_holds() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    book.reserve("a", 500, "r", "h")
    assert book.reserve("a", 200, "s", "i") == Balance(300, 700, 0)


def test_retry_reserve() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    first = book.reserve("a", 500, "r", "h")
    assert book.reserve("a", 500, "r", "h") == first
    assert book.balance("a") == first


def test_capture() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    book.reserve("a", 500, "r", "h")
    assert book.capture("r", 500, "c") == Balance(500, 0, 500)


def test_release() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    book.reserve("a", 500, "r", "h")
    assert book.release("r", "x") == Balance(1000, 0, 0)


def test_release_one_of_two() -> None:
    book = subject()
    book.deposit("a", 1000, "d")
    book.reserve("a", 500, "r", "h")
    book.reserve("a", 200, "s", "i")
    assert book.release("r", "x") == Balance(800, 200, 0)

"""Explicit selector used by the two test suites only."""

from os import environ

from ledger import Ledger as Fixed
from ledger_naive_ai import Ledger as Naive


def subject() -> Fixed | Naive:
    match environ.get("LEDGER_IMPL", "ledger_fixed"):
        case "ledger_fixed":
            return Fixed()
        case "ledger_naive_ai":
            return Naive()
        case other:
            raise ValueError(f"Unknown implementation {other!r}")

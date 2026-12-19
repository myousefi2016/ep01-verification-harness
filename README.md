# The Verification Harness

Companion repository for **AI Software Engineering · Episode 1**.

[Watch Episode 1 on YouTube](https://www.youtube.com/watch?v=R2noskkoufQ)

A $5 capture succeeds, the reply gets lost, and the caller retries with the same key. All 12 happy-path tests pass, yet the baseline records $10 spent. This Python ledger lets you reproduce the failure and verify the repair.

## Run it

Use Python 3.12+, Bash and the `patch` utility. From the repository root, run the following commands.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
chmod +x verify.sh
./verify.sh
```

The script rewrites `verification.log`. **The first four failures are expected.** Three targeted histories uncover three defects. The randomized test finds the retry defect again. The script checks those failures before testing the repair. A successful run exits with status 0.

## Read the output

Selected lines from the bundled log follow in execution order. Timings vary.

```text
12 passed in 0.02s
retry | 50 -> 4 steps
partial | 50 -> 3 steps
closed | 50 -> 4 steps
4 failed, 1 passed in 0.10s
Negative control confirmed
All checks passed!
Success: no issues found in 9 source files
12 passed in 0.01s
10,000 randomized transitions passed
seed=2026 episodes=200 steps=50
5 passed in 0.29s
Verification complete
```

## Inspect each implementation

Use the activated environment. The second pytest command below should exit with status 1.

```bash
export LEDGER_IMPL=ledger_naive_ai
pytest test_ai_unit.py
pytest test_harness.py
```

Select the fix, check the project and run the suites separately or together.

```bash
export LEDGER_IMPL=ledger_fixed
ruff check .
mypy --strict
pytest test_ai_unit.py
pytest test_harness.py
pytest
```

Expect 12 unit tests and 5 harness tests to pass, 17 in total. `LEDGER_IMPL` selects the test subject. `from ledger import Ledger` always loads the fixed class.

## What the oracle catches

Each tuple is (available, reserved, captured) in cents after a 1,000¢ deposit and a 500¢ hold.

| Operation | Baseline | Oracle |
|---|---|---|
| Capture 500¢ and replay the same request | (0, 0, 1000) | (500, 0, 500) |
| Capture 250¢ and close the hold | (500, 250, 250) | (750, 0, 250) |
| Capture 500¢, then release with a new key | (1000, -500, 500) | `ReservationClosed`, still (500, 0, 500) |

All three wrong balances add up to 1,000¢. The oracle derives reserved funds from open holds and compares receipts, rejections and state after every command.

## Try a change

Read `spec.md`, then compare `ledger_naive_ai.py` with `ledger_fixed.py` in `minimal.diff`. Give a fresh coding session the contract and one reduced failure. Keep `oracle_model.py` and the tests read-only. Reproduce the failure before reviewing the smallest fix.

To explore another stream, change `SEED` in `test_harness.py` and run `pytest test_harness.py` with `LEDGER_IMPL=ledger_fixed`. Restore 2026 before rerunning `./verify.sh`, which checks for the recorded seed.

This in-memory model runs sequentially. Database crashes and concurrent retries require separate tests at the commit boundary.

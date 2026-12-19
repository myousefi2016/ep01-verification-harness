#!/usr/bin/env bash
# One negative control is mandatory. All other commands must return zero.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export NO_COLOR=1
unset PYTEST_ADDOPTS
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
run() {
    printf '%s\n' "$*"
    "$@"
}
verify() {
    run python --version
    run ruff --version
    run mypy --version
    run pytest --version
    run python check_diffs.py
    run export LEDGER_IMPL=ledger_naive_ai
    run pytest test_ai_unit.py | tee "$tmp/units"
    grep -Eq '^12 passed in ' "$tmp/units"
    status=0
    run pytest test_harness.py 2>&1 | tee "$tmp/negative" || status=$?
    [[ "$status" == 1 ]] || { echo "Expected pytest failure (exit 1), got $status"; return 1; }
    grep -Eq '^4 failed, 1 passed in ' "$tmp/negative"
    grep -Fxq 'retry | 50 -> 4 steps' "$tmp/negative"
    grep -Fxq 'partial | 50 -> 3 steps' "$tmp/negative"
    grep -Fxq 'closed | 50 -> 4 steps' "$tmp/negative"
    grep -Fxq 'AI Implementation: (0, 0, 1000)' "$tmp/negative"
    grep -Fxq 'AI Implementation: (500, 250, 250)' "$tmp/negative"
    grep -Fxq 'AI Implementation: (1000, -500, 500)' "$tmp/negative"
    grep -Eq '^seed=2026 episode=[0-9]+ \| [0-9]+ -> [0-9]+ steps' "$tmp/negative"
    echo "Negative control confirmed"
    run export LEDGER_IMPL=ledger_fixed
    run ruff check .
    run mypy --strict
    run pytest test_ai_unit.py | tee "$tmp/fixed"
    grep -Eq '^12 passed in ' "$tmp/fixed"
    run pytest test_harness.py | tee "$tmp/campaign"
    grep -Fxq '10,000 randomized transitions passed' "$tmp/campaign"
    grep -Eq '^5 passed in ' "$tmp/campaign"
    echo "Verification complete"
}
verify 2>&1 | tee verification.log

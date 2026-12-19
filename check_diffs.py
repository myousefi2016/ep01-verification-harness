"""Apply the on-screen patches to scratch copies and run the real witnesses."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def apply_patch(work: Path, name: str) -> None:
    source = work / "ledger_naive_ai.py"
    result = subprocess.run(
        ["patch", "-f", "-F", "0", source.name],
        cwd=work,
        input=(ROOT / name).read_bytes(),
        capture_output=True,
        check=True,
    )
    if b"offset" in result.stdout or b"fuzz" in result.stdout:
        raise RuntimeError(f"{name} required an inexact match")


def witnesses(work: Path, name: str, expected: list[str]) -> None:
    # -B prevents stale caches when two patches have identical byte lengths.
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "test_harness.py::test_adversarial_interleavings",
        ],
        cwd=work,
        env=dict(
            os.environ,
            LEDGER_IMPL="ledger_naive_ai",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        ),
        capture_output=True,
        text=True,
    )
    failed = [
        case
        for case in ("retry", "partial", "closed")
        if f"{case} | 50 ->" in result.stdout
    ]
    if (
        failed != expected
        or result.returncode != int(bool(expected))
        or f"{3 - len(expected)} passed" not in result.stdout
        or "ERROR" in result.stdout
    ):
        raise RuntimeError(result.stdout + result.stderr)
    print(
        f"{name}: {3 - len(expected)}/3 witnesses passed, remaining {', '.join(failed) or 'none'}"
    )


def main() -> None:
    with TemporaryDirectory() as folder:
        work = Path(folder)
        for path in ROOT.glob("*.py"):
            shutil.copyfile(path, work / path.name)
        shutil.copyfile(ROOT / "pyproject.toml", work / "pyproject.toml")
        target = work / "ledger_naive_ai.py"
        original = target.read_bytes()
        fixed = (ROOT / "ledger_fixed.py").read_bytes()

        apply_patch(work, "mobile.diff")
        witnesses(work, "mobile.diff", ["partial", "closed"])

        target.write_bytes(original)
        for name, remaining in (
            ("retry.diff", ["partial", "closed"]),
            ("partial.diff", ["closed"]),
            ("release.diff", []),
        ):
            apply_patch(work, name)
            witnesses(work, name, remaining)
        if target.read_bytes() != fixed:
            raise RuntimeError("The staged repair differs from ledger_fixed.py")
        target.write_bytes(original)
        apply_patch(work, "minimal.diff")
        if target.read_bytes() != fixed:
            raise RuntimeError("The overall patch differs from ledger_fixed.py")
        print(
            "Both the three-stage repair and minimal.diff reproduce ledger_fixed.py byte for byte"
        )


if __name__ == "__main__":
    main()

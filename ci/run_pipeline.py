"""Run the CI pipeline locally, stage by stage, exactly as .github/workflows/ci.yml does.

Usage: python ci/run_pipeline.py LABEL [--skip-perf]
Writes evidence/ci/LABEL.log: each stage's command, duration, exit code and output tail, plus the
git commit it ran on. Stops at the first failing stage (like `needs:` in the workflow) and exits 1.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

STAGES: list[tuple[str, list[list[str]]]] = [
    (
        "1 static analysis",
        [
            [PY, "-m", "ruff", "check", "."],
            [PY, "-m", "ruff", "format", "--check", "."],
            [PY, "-m", "mypy", "src"],
        ],
    ),
    (
        "2 unit",
        [
            [
                PY,
                "-m",
                "pytest",
                "tests/unit",
                "-q",
                "--cov=cronlens",
                "--cov-branch",
                "--cov-report=",
            ]
        ],
    ),
    (
        "3 integration + system",
        [
            [
                PY,
                "-m",
                "pytest",
                "tests/integration",
                "tests/system",
                "-q",
                "--cov=cronlens",
                "--cov-branch",
                "--cov-append",
                "--cov-report=",
            ]
        ],
    ),
    (
        "4 property, differential, fuzz",
        [
            [
                PY,
                "-m",
                "pytest",
                "tests/property",
                "tests/differential",
                "tests/fuzz",
                "-q",
                "--cov=cronlens",
                "--cov-branch",
                "--cov-append",
                "--cov-report=",
            ]
        ],
    ),
    ("5 coverage gate", [[PY, "-m", "coverage", "report", "--fail-under=95"]]),
    (
        "6 performance gate",
        [
            [PY, "tools/bench.py", "ci-local", "--cases", "1000"],
            [PY, "tools/bench_scheduler.py", "ci-local"],
            [
                PY,
                "tools/check_targets.py",
                "evidence/bench/ci-local.json",
                "evidence/bench/scheduler-ci-local.json",
                "--margin",
                "2",
            ],
        ],
    ),
]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--skip-perf", action="store_true")
    args = ap.parse_args()
    env = {**os.environ, "HYPOTHESIS_PROFILE": "ci"}
    (ROOT / ".coverage").unlink(missing_ok=True)
    lines = [
        f"pipeline run: {args.label}",
        f"started:      {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"commit:       {git('rev-parse', '--short', 'HEAD')} ({git('log', '-1', '--format=%s')})",
        f"branch:       {git('rev-parse', '--abbrev-ref', 'HEAD')}",
        f"dirty files:  {git('status', '--porcelain', '--untracked-files=no') or 'none'}",
        "",
    ]
    ok = True
    for name, commands in STAGES:
        if args.skip_perf and name.startswith("6"):
            lines.append(f"[SKIP] {name}")
            continue
        started = time.perf_counter()
        for cmd in commands:
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)
            if result.returncode != 0:
                ok = False
                tail = (result.stdout + result.stderr).strip().splitlines()[-25:]
                lines.append(f"[FAIL] {name}  ({time.perf_counter() - started:.1f}s)")
                lines.append(
                    f"       command: {' '.join(Path(c).name if c == PY else c for c in cmd)}"
                )
                lines.extend("       | " + t for t in tail)
                break
        if not ok:
            lines.append("")
            lines.append("PIPELINE FAILED: later stages not run")
            break
        lines.append(f"[PASS] {name}  ({time.perf_counter() - started:.1f}s)")
    else:
        lines.append("")
        lines.append("PIPELINE PASSED")
    out = ROOT / "evidence" / "ci" / f"{args.label}.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

"""Benchmark next_run latency (QR-2) with percentiles and bootstrap confidence intervals.

Usage: python tools/bench.py LABEL [--cases N] [--seed S]
Writes evidence/bench/LABEL.json and prints a summary table.

Method: N seeded random (expression, start) cases from tools/cron_gen.py, each timed once with
perf_counter_ns, plus a fixed "worst case" suite (29 Feb, impossible dates). The median and 99th
percentile get 95% confidence intervals from 2,000 bootstrap resamples, so a comparison between two
versions is a comparison of intervals, not of single noisy numbers.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import platform
import random
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cron_gen import random_expression, random_start  # noqa: E402

from cronlens.parser import parse  # noqa: E402
from cronlens.schedule import NoRunError, next_run  # noqa: E402

WORST_CASES = [
    ("0 0 29 2 *", datetime(2096, 3, 1, tzinfo=UTC)),  # 8-year gap
    ("0 0 30 2 *", datetime(2026, 1, 1, tzinfo=UTC)),  # never: full horizon
    ("0 0 31 4 *", datetime(2026, 1, 1, tzinfo=UTC)),  # never: full horizon
    ("59 23 31 12 *", datetime(2026, 1, 1, tzinfo=UTC)),  # once a year
]


def percentile(sorted_values: list[float], p: float) -> float:
    k = (len(sorted_values) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (k - lo)


def bootstrap_ci(
    values: list[float], p: float, rng: random.Random, reps: int = 2000
) -> list[float]:
    estimates = []
    for _ in range(reps):
        sample = sorted(rng.choices(values, k=len(values)))
        estimates.append(percentile(sample, p))
    estimates.sort()
    return [percentile(estimates, 0.025), percentile(estimates, 0.975)]


def time_call(expr: str, start: datetime) -> float:
    parsed = parse(expr)
    t0 = time.perf_counter_ns()
    with contextlib.suppress(NoRunError):
        next_run(parsed, start)
    return (time.perf_counter_ns() - t0) / 1e6  # milliseconds


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--cases", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    cases = [(random_expression(rng), random_start(rng)) for _ in range(args.cases)]
    times = sorted(time_call(e, s) for e, s in cases)
    worst = {e: round(time_call(e, s), 3) for e, s in WORST_CASES}

    ci_rng = random.Random(1)
    result = {
        "label": args.label,
        "cases": args.cases,
        "seed": args.seed,
        "machine": f"{platform.processor() or platform.machine()} / "
        f"Python {platform.python_version()}",
        "median_ms": round(statistics.median(times), 4),
        "median_ci95_ms": [round(x, 4) for x in bootstrap_ci(times, 0.5, ci_rng)],
        "p99_ms": round(percentile(times, 0.99), 4),
        "p99_ci95_ms": [round(x, 4) for x in bootstrap_ci(times, 0.99, ci_rng)],
        "max_ms": round(times[-1], 3),
        "worst_cases_ms": worst,
        "targets": {"median_ms": 0.5, "p99_ms": 5, "worst_ms": 50},
    }
    out = Path(__file__).resolve().parents[1] / "evidence" / "bench" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

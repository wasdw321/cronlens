"""Benchmark one scheduler tick over 1,000 jobs (QR-3: <= 250 ms).

Usage: python tools/bench_scheduler.py LABEL [--jobs N] [--ticks T]
Writes evidence/bench/scheduler-LABEL.json.

1,000 jobs with seeded random expressions (tools/cron_gen.py) and zones are stored in a temporary
SQLite file. The clock then advances one minute per tick and each tick is timed; the median, 95th
percentile and maximum get bootstrap 95% confidence intervals.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import bootstrap_ci, percentile  # noqa: E402
from cron_gen import random_expression  # noqa: E402

from cronlens.scheduler import Scheduler  # noqa: E402
from cronlens.store import JobStore  # noqa: E402

ZONES = ["UTC", "Europe/London", "America/New_York", "Asia/Kolkata", "Australia/Lord_Howe"]


class StepClock:
    def __init__(self, start: datetime) -> None:
        self.t = start

    def now(self) -> datetime:
        return self.t


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--jobs", type=int, default=1000)
    ap.add_argument("--ticks", type=int, default=30)
    args = ap.parse_args()
    rng = random.Random(7)
    start = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = StepClock(start)
    with tempfile.TemporaryDirectory() as tmp:
        store = JobStore(Path(tmp) / "bench.db")
        for i in range(args.jobs):
            store.add_job(f"job{i}", random_expression(rng), rng.choice(ZONES), start)
        scheduler = Scheduler(store, clock, lambda job, when: None)
        times = []
        for _ in range(args.ticks):
            clock.t += timedelta(minutes=1)
            t0 = time.perf_counter()
            scheduler.tick()
            times.append((time.perf_counter() - t0) * 1000)
        store.close()
    times.sort()
    ci_rng = random.Random(1)
    result = {
        "label": args.label,
        "jobs": args.jobs,
        "ticks": args.ticks,
        "median_ms": round(statistics.median(times), 2),
        "median_ci95_ms": [round(x, 2) for x in bootstrap_ci(times, 0.5, ci_rng)],
        "p95_ms": round(percentile(times, 0.95), 2),
        "p95_ci95_ms": [round(x, 2) for x in bootstrap_ci(times, 0.95, ci_rng)],
        "max_ms": round(times[-1], 2),
        "targets": {"tick_ms": 250},
    }
    out = (
        Path(__file__).resolve().parents[1] / "evidence" / "bench" / f"scheduler-{args.label}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

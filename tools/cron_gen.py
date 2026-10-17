"""Seeded random generator of valid cron expressions and start times.

Used by the benchmark and the statistical reliability run, so both use the same, reproducible
input distribution. The distribution deliberately over-weights the risky cases: restricted
day-of-month AND day-of-week (the OR rule), days 29-31, February, and steps.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

FIELD_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]


def random_item(rng: random.Random, low: int, high: int) -> str:
    kind = rng.choices(["star", "value", "range", "step", "range_step"], [3, 4, 2, 2, 1])[0]
    a, b = sorted(rng.sample(range(low, high + 1), 2))
    if kind == "star":
        return "*"
    if kind == "value":
        return str(rng.randint(low, high))
    if kind == "range":
        return f"{a}-{b}"
    if kind == "step":
        return f"*/{rng.randint(1, high - low + 1)}"
    return f"{a}-{b}/{rng.randint(1, b - a + 1)}"


def random_field(rng: random.Random, position: int) -> str:
    low, high = FIELD_RANGES[position]
    if position == 2 and rng.random() < 0.15:
        return str(rng.choice([29, 30, 31]))  # month-end edge cases
    if position == 3 and rng.random() < 0.1:
        return "2"  # February
    count = rng.choices([1, 2, 3], [6, 2, 1])[0]
    return ",".join(random_item(rng, low, high) for _ in range(count))


def random_expression(rng: random.Random) -> str:
    return " ".join(random_field(rng, i) for i in range(5))


def random_start(rng: random.Random) -> datetime:
    base = datetime(2000, 1, 1, tzinfo=UTC)
    return base + timedelta(minutes=rng.randrange(60 * 24 * 366 * 100), seconds=rng.randrange(60))

"""Match times against a cron expression and find the next run times."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from cronlens.parser import CronExpr, parse

MAX_RUNS = 1000
SEARCH_HORIZON = timedelta(days=366 * 9)  # FR-S5: longest gap between 29 Februaries is 8 years
ONE_MINUTE = timedelta(minutes=1)


class NoRunError(Exception):
    """Raised when an expression has no run within the search horizon (e.g. ``0 0 30 2 *``)."""


def matches(expr: CronExpr, t: datetime) -> bool:
    """True if the wall-clock time ``t`` matches ``expr`` (seconds are ignored)."""
    if t.minute not in expr.minutes or t.hour not in expr.hours or t.month not in expr.months:
        return False
    return _day_matches(expr, t)


def _day_matches(expr: CronExpr, t: datetime) -> bool:
    dom_ok = t.day in expr.days_of_month
    dow_ok = (t.isoweekday() % 7) in expr.days_of_week  # cron: Sunday = 0
    if expr.dom_restricted and expr.dow_restricted:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def next_run(expr: CronExpr | str, after: datetime) -> datetime:
    """Return the earliest time strictly after ``after`` that matches ``expr`` (UTC)."""
    if isinstance(expr, str):
        expr = parse(expr)
    start = after.astimezone(UTC).replace(second=0, microsecond=0) + ONE_MINUTE
    limit = start + SEARCH_HORIZON
    t = start
    # Simplest correct search: try every minute. Slow, but obviously right.
    while t <= limit:
        if matches(expr, t):
            return t
        t += ONE_MINUTE
    raise NoRunError(f"no run of {expr.source!r} within 9 years of {after.isoformat()}")


def next_runs(expr: CronExpr | str, after: datetime, n: int) -> list[datetime]:
    """Return the next ``n`` run times after ``after`` (1 <= n <= 1000)."""
    if not 1 <= n <= MAX_RUNS:
        raise ValueError(f"n must be between 1 and {MAX_RUNS}, got {n}")
    if isinstance(expr, str):
        expr = parse(expr)
    runs: list[datetime] = []
    t = after
    for _ in range(n):
        t = next_run(expr, t)
        runs.append(t)
    return runs

"""Match times against a cron expression and find the next run times."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cronlens.parser import CronExpr, parse

MAX_RUNS = 1000
SEARCH_HORIZON = timedelta(days=366 * 9)  # FR-S5: longest gap between 29 Februaries is 8 years
ONE_MINUTE = timedelta(minutes=1)


class NoRunError(Exception):
    """Raised when an expression has no run within the search horizon (e.g. ``0 0 30 2 *``)."""


class UnknownZoneError(ValueError):
    """Raised for a time zone name that is not in the IANA database."""


def get_zone(tz: str | tzinfo) -> tzinfo:
    """Return a tzinfo for ``tz`` (an IANA name or an existing tzinfo)."""
    if isinstance(tz, tzinfo):
        return tz
    try:
        return ZoneInfo(tz)
    # OSError: on Windows, zoneinfo turns the key into a file path, and characters such as '"'
    # make opening that path fail with OSError rather than ZoneInfoNotFoundError (BUG-2).
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise UnknownZoneError(f"unknown time zone {tz!r}") from exc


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


def _resolve(wall: datetime, zone: tzinfo) -> datetime | None:
    """Attach ``zone`` to a naive wall-clock time.

    Returns None if the time does not exist (spring-forward gap, FR-T2). For a time that occurs
    twice (fall-back, FR-T3) the first occurrence (fold=0) is returned.
    """
    aware = wall.replace(tzinfo=zone, fold=0)
    round_trip = aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
    return aware if round_trip == wall else None


def next_run(expr: CronExpr | str, after: datetime, tz: str | tzinfo = "UTC") -> datetime:
    """Return the earliest time strictly after ``after`` that matches ``expr`` in zone ``tz``.

    ``after`` may be aware (any zone) or naive (read as wall-clock time in ``tz``). The result is
    aware, in ``tz``.
    """
    if isinstance(expr, str):
        expr = parse(expr)
    zone = get_zone(tz)
    if after.tzinfo is None:
        after = after.replace(tzinfo=zone)
    wall = after.astimezone(zone).replace(tzinfo=None, second=0, microsecond=0) + ONE_MINUTE
    limit = wall + SEARCH_HORIZON
    # Simplest correct search: try every wall-clock minute. Slow, but obviously right.
    while wall <= limit:
        if matches(expr, wall):
            candidate = _resolve(wall, zone)
            # Compare instants in UTC: Python compares two datetimes that share a tzinfo by wall
            # time and ignores `fold`, which is wrong inside a fall-back overlap (BUG-1).
            if candidate is not None and candidate.astimezone(UTC) > after.astimezone(UTC):
                return candidate
        wall += ONE_MINUTE
    raise NoRunError(f"no run of {expr.source!r} within 9 years of {after.isoformat()}")


def next_runs(
    expr: CronExpr | str, after: datetime, n: int, tz: str | tzinfo = "UTC"
) -> list[datetime]:
    """Return the next ``n`` run times after ``after`` in zone ``tz`` (1 <= n <= 1000)."""
    if not 1 <= n <= MAX_RUNS:
        raise ValueError(f"n must be between 1 and {MAX_RUNS}, got {n}")
    if isinstance(expr, str):
        expr = parse(expr)
    runs: list[datetime] = []
    t = after
    for _ in range(n):
        t = next_run(expr, t, tz)
        runs.append(t)
    return runs

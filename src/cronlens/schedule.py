"""Match times against a cron expression and find the next run times."""

from __future__ import annotations

import bisect
from datetime import UTC, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cronlens.parser import CronExpr, parse

MAX_RUNS = 1000
SEARCH_HORIZON = timedelta(days=366 * 9)  # FR-S5: longest gap between 29 Februaries is 8 years
ONE_MINUTE = timedelta(minutes=1)
ONE_HOUR = timedelta(hours=1)
ONE_DAY = timedelta(days=1)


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


def _next_wall(expr: CronExpr, t: datetime, limit: datetime) -> datetime | None:
    """Earliest wall-clock minute >= ``t`` (naive) that matches ``expr``, or None after ``limit``.

    Field-skipping search: instead of trying every minute, jump straight to the next allowed
    month, day, hour or minute. Each jump resets the smaller fields to their minimum.
    """
    months, hours, minutes = sorted(expr.months), sorted(expr.hours), sorted(expr.minutes)
    while t <= limit:
        if t.month not in expr.months:
            t = _next_month_start(t, months)
        elif not _day_matches(expr, t):
            t = datetime(t.year, t.month, t.day) + ONE_DAY
        elif t.hour not in expr.hours:
            later = _first_after(hours, t.hour)
            t = (
                t.replace(hour=later, minute=0)
                if later is not None
                else (datetime(t.year, t.month, t.day) + ONE_DAY)
            )
        elif t.minute not in expr.minutes:
            later = _first_after(minutes, t.minute)
            t = t.replace(minute=later) if later is not None else (t.replace(minute=0) + ONE_HOUR)
        else:
            return t
    return None


def _first_after(values: list[int], current: int) -> int | None:
    """Smallest value in sorted ``values`` that is > ``current``, or None."""
    i = bisect.bisect_right(values, current)
    return values[i] if i < len(values) else None


def _next_month_start(t: datetime, months: list[int]) -> datetime:
    later = _first_after(months, t.month)
    if later is not None:
        return datetime(t.year, later, 1)
    return datetime(t.year + 1, months[0], 1)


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
    while (found := _next_wall(expr, wall, limit)) is not None:
        candidate = _resolve(found, zone)
        # Compare instants in UTC: Python compares two datetimes that share a tzinfo by wall
        # time and ignores `fold`, which is wrong inside a fall-back overlap (BUG-1).
        if candidate is not None and candidate.astimezone(UTC) > after.astimezone(UTC):
            return candidate
        wall = found + ONE_MINUTE  # time does not exist (DST gap) or is not after: keep going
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

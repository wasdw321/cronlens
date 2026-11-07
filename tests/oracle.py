"""Reference oracle: the original minute-stepping search, frozen at tag v0.3-search (+ BUG-1 fix).

It is slow but obviously correct, so it is kept permanently as the oracle that the optimised
search in src/cronlens/schedule.py is checked against (differential and property tests).
It deliberately shares only `matches()` and `get_zone()` with the product code.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo

from cronlens.parser import CronExpr
from cronlens.schedule import NoRunError, get_zone, matches

ONE_MINUTE = timedelta(minutes=1)
HORIZON = timedelta(days=366 * 9)


def oracle_next_run(expr: CronExpr, after: datetime, tz: str | tzinfo = "UTC") -> datetime:
    zone = get_zone(tz)
    if after.tzinfo is None:
        after = after.replace(tzinfo=zone)
    wall = after.astimezone(zone).replace(tzinfo=None, second=0, microsecond=0) + ONE_MINUTE
    limit = wall + HORIZON
    while wall <= limit:
        if matches(expr, wall):
            aware = wall.replace(tzinfo=zone, fold=0)
            exists = aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None) == wall
            if exists and aware.astimezone(UTC) > after.astimezone(UTC):
                return aware
        wall += ONE_MINUTE
    raise NoRunError(expr.source)
